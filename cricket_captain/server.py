"""Web game: pick an XI, win the toss, captain India live.

    python3 -m cricket_captain.server            # http://127.0.0.1:8765

Standard library only. Lobbies and games live in memory.
"""

import argparse
import json
import pathlib
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cricket_captain import game as G
from cricket_captain import mechanics as mx
from cricket_captain import squads
from cricket_captain import tournament as T

WEB = pathlib.Path(__file__).resolve().parent / "web"
MAX_ITEMS = 64
LOBBIES, GAMES, CUPS = OrderedDict(), OrderedDict(), OrderedDict()
STORE_LOCK = threading.Lock()


def remember(store, item):
    with STORE_LOCK:
        store[item.id] = item
        while len(store) > MAX_ITEMS:
            store.popitem(last=False)


def rate(runs, balls):
    return round(6 * runs / balls, 2) if balls else None


# ---------- match state for the browser ----------

def batter_json(g, team, name, inn, live):
    m = g.match
    c = inn.cards.get(name)
    a = team.attrs.get(name)
    out = {"name": name, "full": team.display(name), "short": a.short if a else name,
           "hand": team.hand(name), "role": team.roles.get(name)}
    if c:
        out.update(runs=c.runs, balls=c.balls, fours=c.fours, sixes=c.sixes,
                   sr=round(100 * c.runs / c.balls, 1) if c.balls else None, dismissal=c.dismissal,
                   at_crease=live and name in (inn.striker, inn.non_striker),
                   on_strike=live and name == inn.striker,
                   form=mx.form_label(m.form.get(name, (None, None))[0] or 1.0, c.balls))
    return out


def innings_json(g, inn, live):
    bat, bowl = inn.batting, inn.bowling
    return {
        "number": inn.number, "batting": bat.short, "bowling": bowl.short,
        "runs": inn.runs, "wickets": inn.wickets, "overs": inn.overs_str, "legal": inn.legal,
        "overs_limit": inn.overs, "target": inn.target, "extras": inn.extras, "done": inn.done,
        "batters": [batter_json(g, bat, n, inn, live) for n in inn.cards],
        "yet_to_bat": [batter_json(g, bat, n, inn, live) for n in inn.yet_to_bat],
        "bowlers": [{"name": b.name, "full": bowl.display(b.name), "overs": b.overs, "maidens": b.maidens,
                     "runs": b.runs, "wickets": b.wickets, "econ": rate(b.runs, b.balls),
                     "wides": b.wides, "noballs": b.noballs, "bowling": live and b.name == inn.bowler}
                    for b in inn.bowl_cards.values() if b.balls or b.name == inn.bowler],
        "fow": [dict(f, full=bat.display(f["player"])) for f in inn.fow],
        "overs_log": inn.overs_log, "partnership": inn.partnership,
    }


def projections(m, batter, bowler):
    """Expected runs per over and wicket chance per over for each aggression level."""
    out = {}
    for level in mx.AGGRESSION:
        runs, wk = m.expected_over(bowler, aggression=level, batters=[batter])
        out[level] = {"runs": runs, "wicket": wk}
    return out


def live_json(g):
    m = g.match
    inn = m.inn
    if m.result:
        return None
    you, o = m.teams[g.human], g.orders
    out = {"human_batting": inn.batting.short == g.human, "over": inn.over_number,
           "phase": ("Powerplay", "Middle overs", "Death overs")[inn.phase]}
    bowler = inn.bowler or inn.last_bowler
    if bowler:
        card = inn.bowl_cards.get(bowler)
        out["bowler"] = {"name": bowler, "full": inn.bowling.display(bowler),
                         "style": squads.STYLE_TEXT.get(inn.bowling.style(bowler), ""),
                         "style_code": inn.bowling.style(bowler),
                         "figures": f"{card.overs}-{card.maidens}-{card.runs}-{card.wickets}" if card else "",
                         "form": mx.form_label(m.form.get(bowler, (None, None))[1] or 1.0, card.balls if card else 0),
                         "plan": inn.plan, "field": inn.field, "between_overs": inn.bowler is None}
    crease = []
    for name in (inn.striker, inn.non_striker):
        if not name:
            continue
        b = batter_json(g, inn.batting, name, inn, True)
        b["aggression"] = inn.aggression.get(name, "balanced")
        b["auto"] = o.aggression.get(name) is None if inn.batting.short == g.human else None
        if bowler:
            b["matchup"] = mx.matchup_text(inn.bowling.style(bowler), inn.batting.hand(name))
            if inn.batting.short == g.human:
                b["projection"] = projections(m, name, bowler)
        crease.append(b)
    out["crease"] = crease
    if inn.batting.short == g.human:
        out["order"] = [dict(batter_json(g, you, n, inn, True), preset=o.aggression.get(n))
                        for n in inn.yet_to_bat]
    else:
        roster = []
        nxt = inn.over_number if inn.bowler is None else inn.over_number + 1
        for name in you.bowlers:
            card = inn.bowl_cards.get(name)
            used = card.balls // 6 if card else 0
            status = None
            if used >= inn.quota:
                status = f"has bowled all {inn.quota} overs"
            elif name == inn.bowler:
                status = "is bowling this over"
            elif name == inn.last_bowler and inn.bowler is None:
                status = "bowled the last over"
            runs, wk = m.expected_over(name, plan=o.plan.get(name) or "mix",
                                       field=o.field.get(name) or "balanced") if crease else (None, None)
            roster.append({"name": name, "full": you.display(name), "short": you.attrs[name].short,
                           "style": squads.STYLE_TEXT.get(you.style(name), ""), "used": used,
                           "quota": inn.quota, "figures": f"{card.overs}-{card.maidens}-{card.runs}-{card.wickets}"
                           if card and card.balls else "", "status": status,
                           "exp_runs": runs, "exp_wicket": wk, "plan": o.plan.get(name),
                           "field": o.field.get(name)})
        out["roster"] = roster
        if inn.bowler and crease:
            # each plan (with the current field) and each field (with the current plan) side by side
            proj = lambda plan, field: dict(zip(("runs", "wicket"), m.expected_over(inn.bowler, plan=plan, field=field)))
            out["tactics"] = {"plans": {p: proj(p, inn.field) for p in mx.PLANS},
                              "fields": {f: proj(inn.plan, f) for f in mx.FIELDS}}
        out["next_over"] = nxt
        out["planned"] = o.bowling_plan.get(nxt)
        bad = set(g.conflicts())
        out["plan_strip"] = [{"over": i, "bowler": o.bowling_plan.get(i), "conflict": i in bad,
                              "actual": next((x["bowler"] for x in inn.overs_log if x["over"] == i + 1), None)}
                             for i in range(inn.overs)]
    return out


def call_json(g):
    if not g.needs_human():
        return None
    m = g.match
    inn = m.inn
    bowler = inn.bowler or inn.last_bowler
    opts = []
    for name in inn.yet_to_bat:
        b = batter_json(g, inn.batting, name, inn, True)
        if bowler:
            b["matchup"] = mx.matchup_text(inn.bowling.style(bowler), inn.batting.hand(name))
            r, w = m.expected_over(bowler, aggression="balanced", batters=[name])
            b["projection"] = {"runs": r, "wicket": w}
        b["preset"] = g.orders.aggression.get(name)
        b["auto_level"] = g.captains[g.human].auto_aggression(m, name)
        opts.append(b)
    last = next((e for e in reversed(m.events) if e.outcome == "W"), None)
    return {"kind": "new_batter", "options": opts, "out": last.text if last else "",
            "bowler": inn.bowling.display(bowler) if bowler else None,
            "bowler_style": squads.STYLE_TEXT.get(inn.bowling.style(bowler), "") if bowler else ""}


def state_json(g, since=0, notices_since=0):
    m = g.match
    inn = m.inn
    over_events = [e for e in m.events if e.innings == inn.number and e.over == inn.over_number]
    if not over_events and inn.legal:
        over_events = [e for e in m.events if e.innings == inn.number and e.over == inn.over_number - 1]
    teams = {t.short: {"short": t.short, "name": t.name, "color": t.color, "ink": t.ink} for t in m.teams.values()}
    return {
        "id": g.id, "title": m.title, "human": g.human, "ai": g.ai, "teams": teams,
        "conditions": g.conditions.describe(), "real_result": g.scenario.real_result,
        "innings": [innings_json(g, i, i is inn and not m.result) for i in m.innings],
        "this_over": [{"outcome": e.outcome, "runs": e.runs, "text": e.text} for e in over_events],
        "need": None if m.result else inn.need, "balls_left": inn.balls_left,
        "rrr": rate(inn.need, inn.balls_left) if inn.need is not None and inn.balls_left and not m.result else None,
        "crr": rate(inn.runs, inn.legal),
        "events": [{"i": k, "innings": e.innings, "over": e.over, "ball": e.ball, "outcome": e.outcome,
                    "runs": e.runs, "score": e.score, "wickets": e.wickets, "text": e.text, "tags": list(e.tags)}
                   for k, e in enumerate(m.events) if k >= since],
        "n_events": len(m.events), "winprob": g.winprob,
        "live": live_json(g), "call": call_json(g),
        "notices": g.notices[notices_since:], "n_notices": len(g.notices),
        "result": m.result, "winner": m.winner,
        "levels": list(mx.AGGRESSION), "level_text": mx.AGGRESSION_TEXT,
        "plans": list(mx.PLANS), "plan_text": mx.PLAN_TEXT,
        "fields": list(mx.FIELDS), "field_text": mx.FIELD_TEXT,
        "cup": cup_link(g),
    }


def cup_link(g):
    """For a World Cup match: the cup's id and the recorded result (which includes a super over)."""
    if not g.cup:
        return None
    cup, fid = g.cup
    r = cup.results.get(fid)
    return {"id": cup.id, "fixture": fid, "stage": T.FIXTURE[fid].stage, "result": r["text"] if r else None}


# ---------- endpoints ----------

def get_lobby(body):
    lb = LOBBIES.get(body.get("lobby", ""))
    if not lb:
        raise LookupError("this team sheet has expired: start again")
    return lb


def get_cup(body):
    cup = CUPS.get(body.get("cup", ""))
    if not cup:
        raise LookupError("this World Cup has expired: start a new one")
    return cup


def cup_lobby(cup, fx):
    """The team sheet for the human side's next World Cup match (one per fixture)."""
    lb = cup.lobbies.get(fx.id)
    if lb is None or lb.id not in LOBBIES:
        lb = G.Lobby(cup.scenario(fx), seed=cup.match_seed(fx), model=cup.model, cup=(cup, fx.id))
        lb.on_end = lambda m, cup=cup, fx=fx, lb=lb: cup.record(fx, m, toss=lb.toss_record(),
                                                                labels={cup.human: "person (web game)"})
        cup.lobbies[fx.id] = lb
        remember(LOBBIES, lb)
    return lb


def get_game(body):
    g = GAMES.get(body.get("id", ""))
    if not g:
        raise LookupError("game not found: start a new match")
    return g


def api(path, body):
    if path == "/api/scenarios":
        return [{"id": s.id, "title": s.title, "subtitle": s.subtitle, "real_result": s.real_result,
                 "venue": s.conditions.venue, "pitch": s.conditions.pitch} for s in squads.SCENARIOS.values()]
    if path == "/api/lobby":
        seed = body.get("seed")
        lb = G.Lobby(body.get("scenario", "wc24-final"), body.get("conditions", "real"),
                     int(seed) if seed not in (None, "") else None)
        remember(LOBBIES, lb)
        return lb.setup_json()
    if path == "/api/cup/new":
        seed = body.get("seed")
        cup = T.Cup(seed=int(seed) if seed not in (None, "") else None)
        remember(CUPS, cup)
        return cup.state_json()
    if path == "/api/cup/state":
        return get_cup(body).state_json()
    if path == "/api/cup/next":
        # Play the other sides' matches up to the human side's next one, then hand over its team
        # sheet. Once the human side is out, this plays the rest of the tournament.
        cup = get_cup(body)
        with cup.lock:
            fx = cup.advance()
            return {"cup": cup.state_json(), "setup": cup_lobby(cup, fx).setup_json() if fx else None}
    if path == "/api/toss":
        lb = get_lobby(body)
        lb.check_sheet(body.get("xi", []), body.get("roles", {}), body.get("bowl_roles", {}))
        toss = lb.do_toss(body.get("call"))
        opp = lb.scenario.opponent
        return dict(toss, their_xi=[{"name": n, "full": opp.get(n).full, "bat": opp.get(n).bat,
                                     "bowl_text": squads.STYLE_TEXT.get(opp.get(n).bowl, ""),
                                     "keeper": opp.get(n).keeper} for n in lb.ai_xi])
    if path == "/api/start":
        lb = get_lobby(body)
        g = lb.start(body.get("choice"))
        remember(GAMES, g)
        g.start_grading()
        with g.lock:
            return state_json(g)
    if path == "/api/play":
        g = get_game(body)
        with g.lock:
            until = body.get("until")
            stop = g.play(balls=int(body.get("balls", 1)), until=until,
                          rollouts=40 if until == "end" else G.WINPROB_ROLLOUTS)
            s = state_json(g, int(body.get("since", 0)), int(body.get("notices_since", 0)))
            s["stopped"] = stop
            return s
    if path == "/api/pick":
        g = get_game(body)
        with g.lock:
            g.pick_batter(body.get("batter"), body.get("aggression"))
            return state_json(g, int(body.get("since", 0)), int(body.get("notices_since", 0)))
    if path == "/api/orders":
        g = get_game(body)
        with g.lock:
            g.set_orders(body)
            if body.get("replan"):
                g.replan()
            return state_json(g, int(body.get("since", 0)), int(body.get("notices_since", 0)))
    if path == "/api/report":
        g = get_game(body)
        if not g.match.result:
            raise ValueError("the report is ready when the match ends")
        return g.build_report(wait=False)     # grading runs in the background; the page polls
    raise LookupError("not found")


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
        if path == "/api/scenarios":
            return self._send(200, api(path, {}))
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/hawkeye.js": ("hawkeye.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            name, ctype = files[path]
            return self._send(200, (WEB / name).read_bytes(), ctype)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            self._send(200, api(self.path, body))
        except LookupError as e:
            self._send(404, {"error": str(e)})
        except (ValueError, KeyError, TypeError) as e:
            self._send(400, {"error": str(e)})


def serve(host="127.0.0.1", port=8765):
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Captain's call: T20 captaincy game")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--archive", default=str(pathlib.Path(__file__).resolve().parent / "runs" / "web"),
                    help="folder where every finished match is saved ('' to turn off)")
    args = ap.parse_args(argv)
    G.ARCHIVE_DIR = args.archive or None
    for sc in squads.SCENARIOS.values():
        G.model_for(sc)                 # fit ratings before the first request
    server = serve(args.host, args.port)
    print(f"Captain's call on http://{args.host}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
