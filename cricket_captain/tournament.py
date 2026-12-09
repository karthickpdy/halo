"""The 2024 T20 World Cup from the Super 8: two groups of four, semi-finals, final.

One side (India by default) is captained by a person in the web game, or by any captain
object (rules or a model) through `play_cup`. Every other match is played by the AI captain.
Player ratings use only matches before the Super 8 began; the scoring level is that of the
tournament's matches before then.

Fixtures, venues and real results are from the 2024 tournament (results written from public
records, for reference only: they do not influence the simulation).
"""

import random
import threading
import uuid
from dataclasses import dataclass

from cricket_captain import cricsheet, records, squads
from cricket_captain.ballmodel import BallModel
from cricket_captain.engine import DefaultCaptain, Match, Orders, win_probability
from cricket_captain.game import ai_pick_xi, bat_value, make_team

RATINGS_BEFORE = "2024-06-19"       # the first Super 8 match
BASELINE_PITCH = "flat"             # the surface the scoring level reflects (good Caribbean pitches)
CARIBBEAN = ("Antigua", "Kensington", "Bridgetown", "Gros Islet", "Daren Sammy", "Kingstown", "Arnos Vale",
             "Providence", "Guyana", "Tarouba", "Brian Lara", "Port of Spain", "Queen's Park", "Warner Park",
             "Basseterre", "Windsor Park", "Roseau", "Sabina Park")
TITLE = "T20 World Cup 2024"


@dataclass(frozen=True)
class Fixture:
    id: str
    stage: str
    date: str
    venue: str                      # key of squads.VENUES
    a: str                          # team short name, or a slot filled from earlier results
    b: str
    real: str                       # what happened in 2024

    @property
    def group(self):
        return self.stage if self.stage.startswith("Group") else None


GROUPS = {"Group 1": ["IND", "AUS", "AFG", "BAN"], "Group 2": ["SA", "ENG", "WI", "USA"]}

FIXTURES = [
    Fixture("s8-1", "Group 2", "2024-06-19", "ANT", "USA", "SA", "South Africa 194/4 beat USA 176/6 by 18 runs"),
    Fixture("s8-2", "Group 2", "2024-06-19", "STL", "ENG", "WI", "England 181/2 beat West Indies 180/4 by 8 wickets"),
    Fixture("s8-3", "Group 1", "2024-06-20", "BAR", "AFG", "IND", "India 181/8 beat Afghanistan 134 by 47 runs"),
    Fixture("s8-4", "Group 1", "2024-06-20", "ANT", "AUS", "BAN", "Australia beat Bangladesh by 28 runs (DLS)"),
    Fixture("s8-5", "Group 2", "2024-06-21", "STL", "ENG", "SA", "South Africa 163/6 beat England 156/6 by 7 runs"),
    Fixture("s8-6", "Group 2", "2024-06-21", "BAR", "USA", "WI", "West Indies 130/1 beat USA 128 by 9 wickets"),
    Fixture("s8-7", "Group 1", "2024-06-22", "ANT", "IND", "BAN", "India 196/5 beat Bangladesh 146/8 by 50 runs"),
    Fixture("s8-8", "Group 1", "2024-06-22", "STV", "AFG", "AUS", "Afghanistan 148/6 beat Australia 127 by 21 runs"),
    Fixture("s8-9", "Group 2", "2024-06-23", "BAR", "USA", "ENG", "England 117/0 beat USA 115 by 10 wickets"),
    Fixture("s8-10", "Group 2", "2024-06-23", "ANT", "WI", "SA", "South Africa beat West Indies by 3 wickets (DLS)"),
    Fixture("s8-11", "Group 1", "2024-06-24", "STL", "AUS", "IND", "India 205/5 beat Australia 181/7 by 24 runs"),
    Fixture("s8-12", "Group 1", "2024-06-24", "STV", "AFG", "BAN", "Afghanistan beat Bangladesh by 8 runs (DLS)"),
    Fixture("sf-1", "Semi-final 1", "2024-06-26", "TRI", "1st Group 2", "2nd Group 1",
            "South Africa 60/1 beat Afghanistan 56 by 9 wickets"),
    Fixture("sf-2", "Semi-final 2", "2024-06-27", "GUY", "1st Group 1", "2nd Group 2",
            "India 171/7 beat England 103 by 68 runs"),
    Fixture("final", "Final", "2024-06-29", "BAR", "Winner semi-final 1", "Winner semi-final 2",
            "India 176/7 beat South Africa 169/8 by 7 runs"),
]
FIXTURE = {f.id: f for f in FIXTURES}

# Afghanistan's matches are not on Cricsheet: their usual 2024 XI, written from memory
# (please check).
AFGHANISTAN_XI = ["Rahmanullah Gurbaz", "Ibrahim Zadran", "Azmatullah Omarzai", "Gulbadin Naib",
                  "Najibullah Zadran", "Mohammad Nabi", "Karim Janat", "Rashid Khan", "Noor Ahmad",
                  "Naveen-ul-Haq", "Fazalhaq Farooqi"]
CRICSHEET_TEAM = {"USA": "United States of America"}

_MODEL = None
_MODEL_LOCK = threading.Lock()
_WC = None


def wc_matches():
    """The 2024 World Cup matches on Cricsheet (between full members and the USA)."""
    global _WC
    if _WC is None:
        t20i = cricsheet.load_matches("t20i")
        final = cricsheet.find(t20i, "1415755")
        _WC = [m for m in t20i if m.event == final.event and m.season == final.season]
    return _WC


def real_xi(squad, date, opponent=None):
    """The XI a side really played: in this fixture if it happened (same date and opponent),
    otherwise in its latest World Cup match before `date`. In batting order. A player who is
    not in our squad of 15 (a late replacement) is swapped for the best squad player in the
    same batting role. None if there is no real XI to use."""
    if squad.short == "AFG":
        return list(AFGHANISTAN_XI)
    team = CRICSHEET_TEAM.get(squad.short, squad.country)
    played = [m for m in wc_matches() if team in m.teams and m.date <= date]
    if not played:
        return None
    opp = CRICSHEET_TEAM.get(opponent, squads.SQUADS_2024[opponent].country) if opponent else None
    same = [m for m in played if m.date == date and opp in m.teams]
    m = (same or played)[-1]
    order = []
    for inn in m.innings:
        if inn.team == team:
            order = [n for n in inn.batting_order() if n in m.players[team]]
    xi = order + [n for n in m.players[team] if n not in order]
    known = {p.name: p for p in squad.players}
    out = []
    for n in xi:
        if n in known:
            out.append(n)
            continue
        role = next((p.role for p in squad.players if p.name == n), None)
        spare = [p for p in squad.players if p.name not in xi and p.name not in out]
        same_role = [p for p in spare if role is None or p.role == role] or spare
        out.append(same_role[0].name)
    return out if not squads.validate_xi(squad, out) else None


def cup_model():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            # Scoring level: T20Is in the Caribbean in the two years before the Super 8. (The group
            # stage on record was mostly played on low-scoring US pitches, a poor guide to the
            # Super 8 grounds: first innings 113 there against 171 in the Caribbean.)
            t20i = cricsheet.load_matches("t20i")
            env = [m for m in t20i if "2022-06-01" <= m.date < RATINGS_BEFORE
                   and any(k in m.venue for k in CARIBBEAN)]
            _MODEL = BallModel(cricsheet.load_all(), RATINGS_BEFORE, env_matches=env or None)
        return _MODEL


def toss_choice(conditions):
    """What a captain usually does on winning the toss in these conditions."""
    return "bowl" if conditions.dew == "heavy" or conditions.pitch == "green" else "bat"


def innings_line(inn):
    return f"{inn.runs}/{inn.wickets}" if inn.wickets < 10 else f"{inn.runs}"


class Cup:
    def __init__(self, human="IND", seed=None, model=None, synced=False, win_chance=0):
        self.id = uuid.uuid4().hex[:10]
        self.human = human
        self.seed = seed if seed is not None else random.randrange(1_000_000)
        self.model = model or cup_model()
        self.squads = squads.SQUADS_2024
        self.results = {}           # fixture id -> result dict
        self.slots = {}             # "1st Group 1" -> team short
        self.lobbies = {}           # fixture id -> the web game's team sheet for the human side
        self.match_records = {}     # fixture id -> full publishable record of the match
        self.synced = synced        # synced dice: two captains on the same seed meet the same luck
        self.win_chance = win_chance  # rollouts per over for the human side's win-chance curve (0: off)
        self.lock = threading.RLock()

    # ----- structure -----

    def teams(self, fx):
        a, b = (self.slots.get(x, x) for x in (fx.a, fx.b))
        return (a, b) if a in self.squads and b in self.squads else None

    def next_fixture(self):
        for fx in FIXTURES:
            if fx.id not in self.results:
                return fx if self.teams(fx) else None
        return None

    @property
    def finished(self):
        return "final" in self.results

    @property
    def champion(self):
        return self.results["final"]["winner"] if self.finished else None

    def human_alive(self):
        if self.finished:
            return self.champion == self.human
        fx = self.next_fixture()
        if fx and fx.group:
            return True
        upcoming = [f for f in FIXTURES if f.id not in self.results and self.teams(f)]
        return any(self.human in self.teams(f) for f in upcoming)

    def human_stage(self):
        """How far the human side got: 'Super 8', 'Semi-final', 'Final' or 'Champions'."""
        if self.champion == self.human:
            return "Champions"
        reached = "Super 8"
        for fx in FIXTURES:
            t = self.teams(fx)
            if t and self.human in t and not fx.group:
                reached = "Final" if fx.id == "final" else "Semi-final"
        return reached

    def standings(self, group):
        rows = {t: {"team": t, "p": 0, "w": 0, "l": 0, "nr": 0, "pts": 0, "rf": 0, "bf": 0, "ra": 0, "bb": 0}
                for t in GROUPS[group]}
        for fx in FIXTURES:
            r = self.results.get(fx.id)
            if fx.group != group or not r:
                continue
            for t in (r["a"], r["b"]):
                o = r["b"] if t == r["a"] else r["a"]
                row = rows[t]
                row["p"] += 1
                if r["winner"] == t:
                    row["w"] += 1
                    row["pts"] += 2
                else:
                    row["l"] += 1
                row["rf"] += r["runs"][t]
                row["bf"] += r["balls_for_nrr"][t]
                row["ra"] += r["runs"][o]
                row["bb"] += r["balls_for_nrr"][o]
        for row in rows.values():
            row["nrr"] = round((6 * row["rf"] / row["bf"] if row["bf"] else 0)
                               - (6 * row["ra"] / row["bb"] if row["bb"] else 0), 3)
        # points, then net run rate, then the listed order (the real rules use head-to-head next;
        # exactly equal net run rates are very rare)
        order = GROUPS[group]
        return sorted(rows.values(), key=lambda r: (-r["pts"], -r["nrr"], order.index(r["team"])))

    def _resolve(self):
        for g in GROUPS:
            done = all(f.id in self.results for f in FIXTURES if f.group == g)
            if done:
                table = self.standings(g)
                self.slots[f"1st {g}"], self.slots[f"2nd {g}"] = table[0]["team"], table[1]["team"]
        for n in (1, 2):
            r = self.results.get(f"sf-{n}")
            if r:
                self.slots[f"Winner semi-final {n}"] = r["winner"]

    # ----- playing -----

    def conditions(self, fx):
        return squads.VENUES[fx.venue]

    def real_xi(self, fx, team):
        a, b = self.teams(fx)
        opp = b if team == a else a
        return real_xi(self.squads[team], fx.date, opp) or ai_pick_xi(self.squads[team], self.model,
                                                                     self.conditions(fx).pitch)

    def match_seed(self, fx):
        return random.Random(f"cup:{self.seed}:{fx.id}").randrange(1_000_000)

    def play_auto(self, fx, captains=None, pick_xi=None, choose=None, labels=None):
        """Play a fixture without a person: the AI captains both sides unless `captains` maps a
        team to a captain. `pick_xi(cup, fx, team) -> xi` and `choose(cup, fx, team) -> 'bat'|'bowl'`
        override team selection and the toss choice for teams that supply them."""
        a, b = self.teams(fx)
        cond = self.conditions(fx)
        seed = self.match_seed(fx)
        # The AI sides play the XI they really played; a captain that supplies pick_xi picks its own.
        xis = {t: (pick_xi(self, fx, t) if pick_xi else None) or self.real_xi(fx, t)
               for t in (a, b)}
        rng = random.Random(f"toss:{seed}")
        winner = rng.choice([a, b])
        call = (choose(self, fx, winner) if choose else None) or toss_choice(cond)
        first = winner if call == "bat" else (b if winner == a else a)
        second = b if first == a else a
        teams = {t: make_team(self.squads[t], xis[t]) for t in (a, b)}
        m = Match(self.model, teams[first], teams[second], seed=f"match:{seed}",
                  title=f"{teams[a].name} v {teams[b].name}", venue=cond.venue, pitch=cond.pitch,
                  dew=cond.dew, baseline_pitch=BASELINE_PITCH, synced=self.synced)
        caps = {t: (captains or {}).get(t) or DefaultCaptain() for t in (a, b)}
        curve = None
        if self.win_chance and self.human in (a, b):
            curve = self.play_with_curve(m, caps, fx)
        else:
            m.play(caps)
        self.record(fx, m, toss={"winner": winner, "choice": call}, labels=labels, win_chance=curve)
        return m

    def play_with_curve(self, m, caps, fx):
        """Play over by over, measuring the human side's win chance at the start of each over:
        `win_chance` playouts from that position with the AI captain continuing for both sides.
        The playouts use their own dice, so the match itself is unchanged."""
        curve = []
        rules = {t: DefaultCaptain() for t in m.teams}
        while not m.result:
            inn = m.inn
            seed = random.Random(f"wc:{self.seed}:{fx.id}:{inn.number}:{inn.legal}").randrange(1 << 30)
            curve.append({"innings": inn.number, "over": inn.over_number, "batting": inn.batting.short,
                          "score": [inn.runs, inn.wickets],
                          "p": round(win_probability(m, self.human, self.win_chance, rules, seed), 3)})
            m.play(caps, stop_at_over_end=True)
        curve.append({"innings": m.inn.number, "over": m.inn.over_number, "batting": m.inn.batting.short,
                      "score": [m.inn.runs, m.inn.wickets], "final": True,
                      "p": 1.0 if m.winner == self.human else (0.5 if m.winner == "tie" else 0.0)})
        return curve

    def advance(self):
        """Play AI fixtures until the human side's next fixture (returned) or the end (None)."""
        with self.lock:
            while True:
                fx = self.next_fixture()
                if fx is None:
                    return None
                if self.human in self.teams(fx):
                    return fx
                self.play_auto(fx)

    def record(self, fx, m, toss=None, labels=None, win_chance=None):
        """Store a finished match. `labels` names the captain of a side not led by the AI captain
        (a model id, or a person in the web game)."""
        with self.lock:
            if fx.id in self.results:
                return self.results[fx.id]
            first, second = m.innings[0], m.innings[1]
            a, b = self.teams(fx)
            runs = {first.batting.short: first.runs, second.batting.short: second.runs}
            # net run rate: a side bowled out counts as having faced its full overs
            balls = {inn.batting.short: (inn.overs * 6 if inn.wickets >= 10 else inn.legal) for inn in (first, second)}
            winner, text, so = m.winner, m.result, None
            if winner == "tie":
                winner, so = self.super_over(fx, m)
                text = f"Match tied. {self.squads[winner].country} won the super over ({so})"
            res = {"fixture": fx.id, "a": a, "b": b, "winner": winner, "text": text, "super_over": so,
                   "batting_first": first.batting.short, "runs": runs, "balls_for_nrr": balls,
                   "scores": {first.batting.short: innings_line(first) + f" ({first.overs_str})",
                              second.batting.short: innings_line(second) + f" ({second.overs_str})"},
                   "toss": toss, "human": self.human in (a, b)}
            self.results[fx.id] = res
            self.match_records[fx.id] = records.match_record(
                m, cup_seed=self.seed, fixture=fx.id, stage=fx.stage, date=fx.date,
                captains={t: (labels or {}).get(t) or records.RULES_CAPTAIN for t in (a, b)},
                toss=toss, final_result=text, super_over=so, synced_dice=self.synced, real_2024=fx.real,
                win_chance={"team": self.human, "rollouts": self.win_chance, "by_over": win_chance} if win_chance else None)
            self._resolve()
            return res

    def super_over(self, fx, m):
        """Super overs until one side wins (the side that batted second bats first)."""
        cond = self.conditions(fx)
        bat2, bat1 = m.innings[1].batting, m.innings[0].batting
        for k in range(6):
            orders = {t.short: Orders(order=sorted(t.players, key=lambda n: -bat_value(self.model, t.attrs[n])))
                      for t in (bat1, bat2)}
            so = Match(self.model, bat2, bat1, overs=1, seed=f"so:{self.match_seed(fx)}:{k}", pitch=cond.pitch,
                       dew=cond.dew, baseline_pitch=BASELINE_PITCH, orders=orders, wickets=2, form=False)
            so.play({bat1.short: DefaultCaptain(), bat2.short: DefaultCaptain()})
            line = f"{innings_line(so.innings[0])} v {innings_line(so.innings[1])}"
            if so.winner != "tie":
                return so.winner, line
        winner = random.Random(f"so:{self.seed}:{fx.id}").choice([bat1.short, bat2.short])
        return winner, "tied again; decided by lot"

    # ----- the human side's match, as a web-game scenario -----

    def scenario(self, fx):
        a, b = self.teams(fx)
        opp = b if a == self.human else a
        cond = self.conditions(fx)
        return squads.Scenario(
            f"cup:{self.id}:{fx.id}", f"{self.squads[self.human].country} v {self.squads[opp].country}",
            f"{TITLE} {fx.stage}, {cond.venue.split(', ')[-1]}", None,
            self.squads[self.human], self.squads[opp], cond, f"In 2024: {fx.real}",
            {self.squads[self.human].country: self.real_xi(fx, self.human),
             self.squads[opp].country: self.real_xi(fx, opp)})

    # ----- for the browser -----

    def state_json(self):
        fixtures = []
        for fx in FIXTURES:
            t = self.teams(fx)
            r = self.results.get(fx.id)
            fixtures.append({
                "id": fx.id, "stage": fx.stage, "date": fx.date, "venue": self.conditions(fx).venue,
                "pitch": self.conditions(fx).pitch, "a": t[0] if t else fx.a, "b": t[1] if t else fx.b,
                "known": bool(t), "human": bool(t) and self.human in t, "real": fx.real,
                "result": r and {k: r[k] for k in ("winner", "text", "scores", "super_over")},
            })
        nxt = self.next_fixture()
        return {
            "cup": self.id, "title": TITLE, "seed": self.seed, "human": self.human,
            "teams": {s: {"country": q.country, "short": q.short, "color": q.color, "ink": q.ink}
                      for s, q in self.squads.items()},
            "groups": {g: self.standings(g) for g in GROUPS}, "fixtures": fixtures,
            "next": nxt.id if nxt else None, "next_is_human": bool(nxt) and self.human in self.teams(nxt),
            "finished": self.finished, "champion": self.champion, "alive": self.human_alive(),
            "stage_reached": self.human_stage(),
            "to_check": squads.TO_CHECK,
        }


def play_cup(seed, captain=None, pick_xi=None, choose=None, human="IND", model=None, synced=False, label=None,
             win_chance=0):
    """A whole tournament without a person. `captain()` builds the human side's captain for each
    match (default: the AI captain), so the same code measures rules, a base model and a trained
    one. Returns the finished Cup."""
    cup = Cup(human=human, seed=seed, model=model, synced=synced, win_chance=win_chance)
    while True:
        fx = cup.advance()
        if fx is None:
            return cup
        caps = {human: captain()} if captain else None
        cup.play_auto(fx, captains=caps, labels={human: label} if label else None,
                      pick_xi=(lambda c, f, t: pick_xi(c, f) if t == human else None) if pick_xi else None,
                      choose=(lambda c, f, t: choose(c, f) if t == human else None) if choose else None)
