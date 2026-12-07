"""Web UI for the captain simulator: play a real CSK final as either captain.

    python3 -m cricket_captain.server            # http://127.0.0.1:8765
    python3 -m cricket_captain.server --port 9000 --host 0.0.0.0

Standard library only. Games live in memory.
"""

import argparse
import json
import pathlib
import threading
import uuid
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cricket_captain import presets
from cricket_captain.ballmodel import FIELDS, INTENTS, phase_of
from cricket_captain.engine import DefaultCaptain, win_probability

WEB = pathlib.Path(__file__).resolve().parent / "web"
COLORS = {"CSK": "#F9CD05", "KKR": "#3A225D", "GT": "#1C2C5B", "MI": "#004BA0", "RCB": "#D11D26",
          "SRH": "#F26522", "RR": "#EA1A85", "DCH": "#2D3E50", "DC": "#17449B", "PBKS": "#DD1F2D"}
INK_ON = {"CSK": "#16301F"}          # dark text on light team colours
INTENT_TEXT = {
    "defend": "Protect wickets: fewer boundaries, fewer dismissals",
    "normal": "Play the situation like a typical IPL side",
    "attack": "Go after the bowling: more boundaries, more risk",
    "all_out": "Swing at everything: most runs, most wickets",
}
FIELD_TEXT = {
    "attacking": "Catchers in: more wickets, more boundaries leak",
    "balanced": "Standard field for this phase",
    "defensive": "Boundary riders out: concede singles, save fours",
}
WINPROB_ROLLOUTS = 150
MAX_GAMES = 64


class Game:
    def __init__(self, preset, human, opponent, seed):
        self.id = uuid.uuid4().hex[:10]
        self.preset, self.human, self.opponent, self.seed = preset, human, opponent, seed
        self.match, real, self.rec = presets.build(preset, seed=seed)
        self.captains = {}
        for team in self.match.teams:
            self.captains[team] = real[team] if opponent == "real" else DefaultCaptain()
        self.ai = DefaultCaptain()
        self.winprob = []          # [{innings, over, p}] p = team batting first
        self.first = self.match.innings[0].batting.short
        self.lock = threading.Lock()
        self._record_winprob()

    def _record_winprob(self, n=WINPROB_ROLLOUTS):
        m = self.match
        key = (len(m.innings), m.inn.legal)
        if self.winprob and (self.winprob[-1]["innings"], self.winprob[-1]["ball"]) == key:
            return
        p = win_probability(m, self.first, n=n, seed=len(self.winprob) + 1)
        over = m.inn.legal / 6 + (m.innings[0].overs if len(m.innings) == 2 else 0)
        self.winprob.append({"innings": len(m.innings), "ball": m.inn.legal, "x": round(over, 3),
                             "p": round(p, 3)})

    def advance(self, stop_at_over_end=False, rollouts=WINPROB_ROLLOUTS):
        """Play on until the human must decide, the match ends, or an over ends."""
        m = self.match
        start = (len(m.innings), m.inn.legal)
        stop_for = {self.human} if self.human else set()
        while not m.result:
            d = m.decision()
            if d:
                kind, team = d
                if kind == "bowling":
                    self._record_winprob(rollouts)
                if team in stop_for:
                    return
                if stop_at_over_end and kind == "bowling" and (len(m.innings), m.inn.legal) != start:
                    return
                self.captains[team].decide(m, kind)
                continue
            m.step()
        self.winprob.append({"innings": len(m.innings), "ball": m.inn.legal,
                             "x": round(m.inn.legal / 6 + (m.innings[0].overs if len(m.innings) == 2 else 0), 3),
                             "p": 1.0 if m.winner == self.first else (0.5 if m.winner == "tie" else 0.0)})


GAMES = OrderedDict()
GAMES_LOCK = threading.Lock()


# ---------- state for the browser ----------

def rate(runs, balls):
    return round(6 * runs / balls, 2) if balls else None


def innings_json(inn, current):
    batters = []
    for c in inn.cards.values():
        batters.append({"name": c.name, "runs": c.runs, "balls": c.balls, "fours": c.fours,
                        "sixes": c.sixes, "sr": round(100 * c.runs / c.balls, 1) if c.balls else None,
                        "dismissal": c.dismissal,
                        "at_crease": current and c.name in (inn.striker, inn.non_striker),
                        "on_strike": current and c.name == inn.striker})
    bowlers = [{"name": b.name, "overs": b.overs, "maidens": b.maidens, "runs": b.runs,
                "wickets": b.wickets, "econ": rate(b.runs, b.balls), "wides": b.wides,
                "noballs": b.noballs, "bowling": current and b.name == inn.bowler}
               for b in inn.bowl_cards.values() if b.balls or b.name == inn.bowler]
    return {"number": inn.number, "batting": inn.batting.short, "bowling": inn.bowling.short,
            "runs": inn.runs, "wickets": inn.wickets, "overs": inn.overs_str, "legal": inn.legal,
            "overs_limit": inn.overs, "target": inn.target, "extras": inn.extras,
            "batters": batters, "yet_to_bat": list(inn.yet_to_bat), "bowlers": bowlers,
            "fow": inn.fow, "overs_log": inn.overs_log, "done": inn.done,
            "intent": inn.intent, "field": inn.field, "quota": inn.quota}


def expected_over(m, bowler, intent, field):
    """(expected runs in the over, chance of at least one wicket) against the current pair."""
    inn = m.inn
    phase = phase_of(inn.over_number, inn.overs)
    rpb = w = 0.0
    pair = [b for b in (inn.striker, inn.non_striker) if b]
    for b in pair:
        card = inn.cards[b]
        r, x = m.model.expected(b, bowler, inn.number - 1, phase, card.position, card.balls, intent, field)
        rpb += r / len(pair)
        w += x / len(pair)
    wd, nb = m.model.extras_probs(bowler, phase)
    return round(6 * (rpb + wd + nb), 1), round(1 - (1 - w) ** 6, 2)


def pending_json(game):
    m = game.match
    d = m.decision()
    if not d or d[1] != game.human:
        return None
    kind, team = d
    inn = m.inn
    out = {"kind": kind, "team": team}
    if kind == "bowling":
        legal = set(inn.legal_bowlers())
        rows = []
        for name in inn.bowling.bowlers:
            card = inn.bowl_cards.get(name)
            runs, over_exp = expected_over(m, name, "normal", "balanced")
            c = m.model.card(name)
            rows.append({
                "name": name, "allowed": name in legal, "reason": inn.bowler_status(name),
                "overs_left": inn.quota - inn.overs_bowled(name), "quota": inn.quota,
                "today": f"{card.overs}-{card.maidens}-{card.runs}-{card.wickets}" if card and card.balls else "",
                "career_econ": c.get("bowl_econ"), "career_balls_per_wkt": c.get("bowl_balls_per_wkt"),
                "exp_runs": runs, "exp_wicket": over_exp,
            })
        out["bowlers"] = rows
        out["fields"] = [{"id": f, "text": FIELD_TEXT[f]} for f in FIELDS]
        out["suggested_field"] = DefaultCaptain().bowling(m)[1]
    elif kind == "batting":
        out["intents"] = []
        for i in INTENTS:
            runs, wk = expected_over(m, inn.bowler, i, inn.field)
            out["intents"].append({"id": i, "text": INTENT_TEXT[i], "exp_runs": runs, "exp_wicket": wk})
        out["bowler"] = inn.bowler
        out["field"] = inn.field
    else:
        out["batters"] = [dict(m.model.card(n), name=n) for n in inn.yet_to_bat]
    return out


def state_json(game, since=0):
    m = game.match
    inn = m.inn
    over_events = [e for e in m.events if e.innings == inn.number and e.over == inn.over_number]
    if not over_events and inn.legal:      # new over not started yet: keep showing the last one
        over_events = [e for e in m.events if e.innings == inn.number and e.over == inn.over_number - 1]
    need = inn.need
    teams = [{"short": t.short, "name": t.name, "color": COLORS.get(t.short, "#5D7064"),
              "ink": INK_ON.get(t.short, "#FFFFFF")} for t in m.teams.values()]
    return {
        "id": game.id, "title": m.title, "venue": m.venue, "real_result": presets.describe(game.rec),
        "human": game.human, "opponent": game.opponent, "teams": teams, "first": game.first,
        "innings": [innings_json(i, i is inn and not m.result) for i in m.innings],
        "this_over": [{"outcome": e.outcome, "runs": e.runs} for e in over_events],
        "bowler": inn.bowler, "striker": inn.striker, "non_striker": inn.non_striker,
        "need": need, "balls_left": inn.balls_left,
        "rrr": rate(need, inn.balls_left) if need is not None and inn.balls_left else None,
        "crr": rate(inn.runs, inn.legal),
        "events": [{"i": k, "innings": e.innings, "over": e.over, "ball": e.ball, "outcome": e.outcome,
                    "runs": e.runs, "score": e.score, "wickets": e.wickets, "text": e.text}
                   for k, e in enumerate(m.events) if k >= since],
        "n_events": len(m.events),
        "winprob": game.winprob, "pending": pending_json(game),
        "result": m.result, "winner": m.winner,
    }


# ---------- HTTP ----------

def new_game(body):
    preset = str(body.get("preset") or presets.SHOWCASE[0])
    human = body.get("human") or None
    opponent = body.get("opponent", "ai")
    seed = body.get("seed")
    seed = int(seed) if seed not in (None, "") else uuid.uuid4().int % 1_000_000
    game = Game(preset, human if human != "none" else None, opponent, seed)
    if game.human and game.human not in game.match.teams:
        raise ValueError(f"unknown team {game.human}")
    with GAMES_LOCK:
        GAMES[game.id] = game
        while len(GAMES) > MAX_GAMES:
            GAMES.popitem(last=False)
    with game.lock:
        if game.human:
            game.advance()
    return state_json(game)


def act(body):
    game = GAMES.get(body.get("id", ""))
    if not game:
        raise LookupError("game not found: start a new match")
    action = body.get("action") or {}
    since = int(body.get("since", 0))
    with game.lock:
        m = game.match
        kind = action.get("kind")
        if kind == "decide":
            d = m.decision()
            if not d or d[1] != game.human:
                raise ValueError("it is not your decision")
            m.decide(d[0], bowler=action.get("bowler"), field=action.get("field"),
                     intent=action.get("intent"), batter=action.get("batter"))
            if m.decision() and m.decision()[1] == game.human:   # e.g. bowling then batting
                return state_json(game, since)
            game.advance()
        elif kind == "auto":
            d = m.decision()
            if not d or d[1] != game.human:
                raise ValueError("it is not your decision")
            game.ai.decide(m, d[0])
            if not (m.decision() and m.decision()[1] == game.human):
                game.advance()
        elif kind == "over":
            game.advance(stop_at_over_end=True)
        elif kind == "finish":
            game.advance(rollouts=40)
        else:
            raise ValueError(f"unknown action {kind!r}")
        return state_json(game, since)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 (silence request logs)
        pass

    def _send(self, code, payload, ctype="application/json"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/presets":
            return self._send(200, presets.preset_list())
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            name, ctype = files[path]
            return self._send(200, (WEB / name).read_bytes(), ctype)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/new":
                return self._send(200, new_game(body))
            if self.path == "/api/act":
                return self._send(200, act(body))
            self._send(404, {"error": "not found"})
        except LookupError as e:
            self._send(404, {"error": str(e)})
        except (ValueError, KeyError) as e:
            self._send(400, {"error": str(e)})


def serve(host="127.0.0.1", port=8765):
    server = ThreadingHTTPServer((host, port), Handler)
    return server


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)
    presets.preset_list()            # load data before the first request
    server = serve(args.host, args.port)
    print(f"Captain simulator on http://{args.host}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
