"""Scenario layer: squads with stats, the AI's team selection, bowling plans,
the toss, a live game with a captain's report."""

import json
import math
import pathlib
import random
import threading
import time
import uuid

from cricket_captain import cricsheet, squads
from cricket_captain import mechanics as mx
from cricket_captain.ballmodel import BallModel
from cricket_captain.engine import DefaultCaptain, Match, Orders, OrdersCaptain, Team, win_probability

_MODELS = {}
_LOCK = threading.Lock()
WINPROB_ROLLOUTS = 150
RANK_ROLLOUTS = 60      # per option, to find the most promising alternatives
CONFIRM_ROLLOUTS = 200  # per option, on fresh dice, for the verdict
MIN_EFFECT = 0.02       # a call is good or costly only if the gap beats 2 points...
NOISE_MULT = 2.0        # ...and twice its standard error
SETTLED = 0.03          # below 3% or above 97% the match is treated as settled
CHUNK = 8               # rollouts per turn of the game lock, so play never waits long
ARCHIVE_DIR = None      # set by the server: every finished web match is saved here


def model_for(scenario):
    """Ratings from matches before the real match; scoring level of that tournament so far."""
    with _LOCK:
        if scenario.id not in _MODELS:
            t20i = cricsheet.load_matches("t20i")
            rec = cricsheet.find(t20i, scenario.match_id)
            env = [m for m in t20i if m.event == rec.event and m.season == rec.season and m.date < rec.date]
            _MODELS[scenario.id] = BallModel(cricsheet.load_all(), rec.date, env_matches=env or None)
        return _MODELS[scenario.id]


def player_json(model, p):
    c = model.card(p.name)
    return {
        "name": p.name, "full": p.full, "short": p.short, "bat": p.bat, "bowl": p.bowl,
        "bowl_text": squads.STYLE_TEXT.get(p.bowl, ""), "keeper": p.keeper, "role": p.role,
        "bowl_roles": list(p.bowl_roles), "spinner": p.spinner,
        "bat_sr": c.get("bat_sr"), "bat_avg_balls": c.get("bat_balls_per_out"),
        "balls_batted": c["balls_batted"], "balls_bowled": c["balls_bowled"],
        "bowl_econ": c.get("bowl_econ") if c["balls_bowled"] >= 60 else None,
        "bowl_balls_per_wkt": c.get("bowl_balls_per_wkt") if c["balls_bowled"] >= 60 else None,
    }


# ---------- AI team selection ----------

def bat_value(model, p):
    # A specialist batter with no data at all is simulated as an average player: rate them so.
    unknown = model.balls_batted.get(p.name, 0) == 0 and p.role != "tail"
    c = model.card(p.name, assume_average=unknown)
    if not c.get("bat_sr"):
        return -5.0
    return (c["bat_sr"] - 110) / 15 + (c["bat_balls_per_out"] - 15) / 8


def bowl_value(model, p, pitch):
    if not p.bowl:
        return -9.0
    c = model.card(p.name)
    econ = c.get("bowl_econ", 8.0) if c["balls_bowled"] >= 60 else 8.0
    bpw = c.get("bowl_balls_per_wkt", 22.0) if c["balls_bowled"] >= 60 else 22.0
    v = (8.0 - econ) + (20.0 - bpw) / 6
    if p.spinner:
        v += {"turning": 1.2, "slow": 0.6, "flat": -0.2, "green": -0.4}[pitch]
    else:
        v += {"green": 0.9, "flat": 0.2, "slow": -0.2, "turning": -0.4}[pitch]
    return v


def batting_order(squad, xi, model, roles=None):
    roles = roles or {n: squad.get(n).role for n in xi}
    rank = {"opener": 0, "anchor": 1, "floater": 2, "finisher": 3, "tail": 4}
    return sorted(xi, key=lambda n: (rank[roles[n]], -bat_value(model, squad.get(n))))


def ai_pick_xi(squad, model, pitch):
    """A sensible XI for the conditions: a keeper, six batting options, six bowling options."""
    players = squad.players
    bat = {p.name: bat_value(model, p) for p in players}
    bowl = {p.name: bowl_value(model, p, pitch) for p in players}
    xi = [max((p for p in players if p.keeper), key=lambda p: bat[p.name]).name]
    openers = sorted((p for p in players if p.role == "opener" and p.name not in xi), key=lambda p: -bat[p.name])
    xi += [p.name for p in openers[:2]]
    batters = sorted((p for p in players if p.role in ("anchor", "floater", "finisher") and p.name not in xi),
                     key=lambda p: -(bat[p.name] + (0.8 if p.bowl else 0)))
    for p in batters:
        if len(xi) >= 6:
            break
        xi.append(p.name)
    spin_need = 2 if pitch in ("slow", "turning") else 1
    while len(xi) < 11:
        picked = [squad.get(n) for n in xi]
        n_spin = sum(p.spinner for p in picked)
        n_pace = sum(bool(p.bowl) and not p.spinner for p in picked)
        pool = [p for p in players if p.name not in xi and p.bowl]
        if n_spin < spin_need and any(p.spinner for p in pool):
            pool = [p for p in pool if p.spinner]
        elif n_pace < 3 and any(not p.spinner for p in pool):
            pool = [p for p in pool if not p.spinner]
        if not pool:
            pool = [p for p in players if p.name not in xi]
        xi.append(max(pool, key=lambda p: bowl[p.name] + 0.3 * bat[p.name]).name)
    return batting_order(squad, xi, model)


def auto_bowling_plan(squad, xi, model, pitch, overs=20, start=0, used=None, last=None, keep=None):
    """Over index -> bowler: strike bowlers in the powerplay and at the death, the rest
    between. With start/used/last it re-plans the remaining overs of a live innings,
    keeping legal entries of `keep`."""
    quota = -(-overs // 5)
    bowlers = [squad.get(n) for n in xi if squad.get(n).bowl]
    value = {p.name: bowl_value(model, p, pitch) for p in bowlers}
    used = dict(used or {})
    for p in bowlers:
        used.setdefault(p.name, 0)
    plan = {start - 1: last} if last else {}
    for o, b in sorted((keep or {}).items()):
        if o >= start and b in used and used[b] < quota and plan.get(o - 1) != b and (keep or {}).get(o + 1) != b:
            plan[o] = b
            used[b] += 1
    if start:
        return _fill(plan, used, bowlers, value, quota, overs, start)
    death = sorted(bowlers, key=lambda p: (("death" not in p.bowl_roles), -value[p.name]))[:2]
    pp_overs = list(range(min(6, overs)))
    death_overs = list(range(max(overs - 4, 0), overs))
    for k, o in enumerate(death_overs):
        b = death[k % len(death)].name if death else None
        if b and used[b] < quota:
            plan[o] = b
            used[b] += 1
    pp = sorted(bowlers, key=lambda p: (("powerplay" not in p.bowl_roles), -value[p.name]))
    pp = [p for p in pp if used[p.name] < quota][:2]
    for k, o in enumerate(pp_overs[:4]):
        if pp:
            b = pp[k % len(pp)].name
            if used[b] < min(quota, 2 if b in [d.name for d in death] else quota):
                plan[o] = b
                used[b] += 1

    return _fill(plan, used, bowlers, value, quota, overs, 0)


def _fill(plan, used, bowlers, value, quota, overs, start):
    def ok(name, o):
        return used[name] < quota and plan.get(o - 1) != name and plan.get(o + 1) != name

    for o in range(start, overs):
        if o in plan:
            continue
        phase = "powerplay" if o < 6 else ("death" if o >= overs - 4 else "middle")
        cands = [p for p in bowlers if ok(p.name, o)]
        if not cands:
            cands = [p for p in bowlers if used[p.name] < quota and plan.get(o - 1) != p.name]
        if not cands:
            continue
        best = max(cands, key=lambda p: value[p.name] + (1.5 if phase in p.bowl_roles else 0)
                   - 0.6 * used[p.name])
        plan[o] = best.name
        used[best.name] += 1
    return {o: b for o, b in plan.items() if o >= start}


def plan_conflicts(plan, used, quota, last, start, overs):
    """Over indexes whose planned bowler would break a rule, given overs already bowled."""
    bad, count, prev = set(), dict(used), last
    for o in range(start, overs):
        b = plan.get(o)
        if b is None:
            prev = None
            continue
        count[b] = count.get(b, 0) + 1
        if b == prev or count[b] > quota:
            bad.add(o)
        prev = b
    return bad


def make_team(squad, xi, roles=None, bowl_roles=None):
    attrs = {p.name: p for p in squad.players}
    roles = {n: (roles or {}).get(n) or attrs[n].role for n in xi}
    bowl_roles = {n: tuple((bowl_roles or {}).get(n, attrs[n].bowl_roles)) for n in xi}
    keeper = next((n for n in xi if attrs[n].keeper), None)
    return Team(squad.country, squad.short, list(xi), [n for n in xi if attrs[n].bowl], keeper,
                attrs, roles, bowl_roles, squad.color, squad.ink)


# ---------- lobby: team sheet and toss ----------

class Lobby:
    """Team sheet and toss for one match. `scenario` is a scenario id or a Scenario (a World Cup
    fixture passes its own, with the tournament's `model` and an `on_end(match)` callback)."""

    def __init__(self, scenario, conditions="real", seed=None, model=None, on_end=None, cup=None):
        self.id = uuid.uuid4().hex[:10]
        self.scenario = squads.SCENARIOS[scenario] if isinstance(scenario, str) else scenario
        self.on_end = on_end
        self.cup = cup
        self.seed = seed if seed is not None else random.randrange(1_000_000)
        rng = random.Random(f"lobby:{self.seed}")
        c = self.scenario.conditions
        if conditions == "random":
            c = squads.Conditions(c.venue, rng.choice(list(squads.PITCHES)), rng.choice(["none", "none", "heavy"]),
                                  "Conditions drawn at random for this match")
        self.conditions = c
        self.model = model or model_for(self.scenario)
        # The opponent plays its real XI when the conditions are as on the day; otherwise the
        # rules pick one for the conditions drawn.
        real = self.scenario.real_xi.get(self.scenario.opponent.country)
        if conditions == "real" and real and not squads.validate_xi(self.scenario.opponent, real):
            self.ai_xi = list(real)
        else:
            self.ai_xi = ai_pick_xi(self.scenario.opponent, self.model, c.pitch)
        self.suggested_xi = ai_pick_xi(self.scenario.human, self.model, c.pitch)
        self.toss = None            # {"won": bool, "call": str, "coin": str, "ai_choice": str|None}
        self.sheet = None

    def setup_json(self):
        sc, m = self.scenario, self.model
        return {
            "lobby": self.id, "title": sc.title, "subtitle": sc.subtitle, "seed": self.seed,
            "cup": {"id": self.cup[0].id, "fixture": self.cup[1]} if self.cup else None,
            "conditions": self.conditions.describe(), "real_result": sc.real_result,
            "you": {"country": sc.human.country, "short": sc.human.short, "color": sc.human.color,
                    "ink": sc.human.ink, "players": [player_json(m, p) for p in sc.human.players]},
            "them": {"country": sc.opponent.country, "short": sc.opponent.short, "color": sc.opponent.color,
                     "ink": sc.opponent.ink, "players": [player_json(m, p) for p in sc.opponent.players]},
            "suggested_xi": self.suggested_xi,
            "real_xi": sc.real_xi.get(sc.human.country, []),
            "roles": {r: squads.ROLE_TEXT[r] for r in squads.BAT_ROLES},
        }

    def check_sheet(self, xi, roles, bowl_roles):
        problems = squads.validate_xi(self.scenario.human, xi)
        if problems:
            raise ValueError("; ".join(problems))
        for n, r in (roles or {}).items():
            if r not in squads.BAT_ROLES:
                raise ValueError(f"unknown role {r} for {n}")
        self.sheet = {"xi": list(xi), "roles": roles or {}, "bowl_roles": bowl_roles or {}}

    def do_toss(self, call):
        if call not in ("heads", "tails"):
            raise ValueError("call heads or tails")
        rng = random.Random(f"toss:{self.seed}")
        coin = rng.choice(["heads", "tails"])
        won = coin == call
        ai_choice = None
        if not won:
            ai_choice = "bowl" if self.conditions.dew == "heavy" or self.conditions.pitch == "green" else "bat"
        self.toss = {"won": won, "call": call, "coin": coin, "ai_choice": ai_choice}
        return self.toss

    def toss_record(self):
        """The toss as a match record states it: who won and what they chose."""
        if not self.toss:
            return None
        human, opp = self.scenario.human.short, self.scenario.opponent.short
        if self.toss["won"]:
            return {"winner": human, "choice": self.toss.get("choice")}
        return {"winner": opp, "choice": self.toss["ai_choice"]}

    def start(self, choice=None):
        if not self.sheet or not self.toss:
            raise ValueError("pick your XI and do the toss first")
        if self.toss["won"]:
            self.toss["choice"] = choice
        if self.toss["won"]:
            if choice not in ("bat", "bowl"):
                raise ValueError("choose to bat or bowl")
            human_bats = choice == "bat"
        else:
            human_bats = self.toss["ai_choice"] == "bowl"
        return Game(self, human_bats)


# ---------- the live game ----------

class Game:
    def __init__(self, lobby, human_bats):
        sc = lobby.scenario
        self.id = uuid.uuid4().hex[:10]
        self.lobby = lobby
        self.scenario = sc
        self.conditions = lobby.conditions
        sheet = lobby.sheet
        self.human = sc.human.short
        self.ai = sc.opponent.short
        you = make_team(sc.human, sheet["xi"], sheet["roles"], sheet["bowl_roles"])
        them = make_team(sc.opponent, lobby.ai_xi)
        orders = {self.human: Orders(order=list(sheet["xi"]),
                                     bowling_plan=auto_bowling_plan(sc.human, sheet["xi"], lobby.model,
                                                                    self.conditions.pitch))}
        first, second = (you, them) if human_bats else (them, you)
        self.match = Match(lobby.model, first, second, seed=f"match:{lobby.seed}",
                           title=f"{sc.title}, {sc.subtitle}", venue=self.conditions.venue,
                           pitch=self.conditions.pitch, dew=self.conditions.dew, orders=orders,
                           baseline_pitch=sc.conditions.pitch)
        self.captains = {self.human: OrdersCaptain(self.human), self.ai: DefaultCaptain()}
        self.winprob = []
        self.log = []               # human decisions with snapshots, for the report
        self.notices = []           # messages for the UI (e.g. planned bowler unavailable)
        self.on_end = lobby.on_end
        self.cup = lobby.cup
        self.ended = False
        self.lock = threading.RLock()
        self.report = None
        self._claim = threading.Lock()
        self._worker = None
        self.last_active = time.time()
        self._record_winprob()

    @property
    def orders(self):
        return self.match.orders[self.human]

    def rollout_captains(self):
        return {self.human: OrdersCaptain(self.human), self.ai: DefaultCaptain()}

    def _record_winprob(self, n=WINPROB_ROLLOUTS):
        m = self.match
        key = (len(m.innings), m.inn.legal)
        if self.winprob and (self.winprob[-1]["innings"], self.winprob[-1]["ball"]) == key:
            return
        p = win_probability(m, self.human, n=n, captains=self.rollout_captains(), seed=len(self.winprob) + 1)
        x = m.inn.legal / 6 + (m.innings[0].overs if len(m.innings) == 2 else 0)
        self.winprob.append({"innings": len(m.innings), "ball": m.inn.legal, "x": round(x, 3), "p": round(p, 3)})

    def needs_human(self):
        d = self.match.decision()
        return d if d and d[0] == "new_batter" and d[1] == self.human else None

    def play(self, balls=1, until=None, rollouts=WINPROB_ROLLOUTS):
        """Bowl `balls` deliveries, or until 'over' end / the human's next 'call' / 'end'.
        Stops early when the human must pick a new batter, an innings ends, or the match ends."""
        m = self.match
        self.last_active = time.time()
        start_innings = len(m.innings)
        start_over = m.inn.over_number
        bowled = 0
        while not m.result:
            d = m.decision()
            if d:
                kind, team = d
                if kind == "bowling":
                    self._record_winprob(rollouts)
                    if until == "over" and (m.inn.over_number != start_over or bowled):
                        return "over"
                if kind == "new_batter" and team == self.human:
                    return "call"
                if team == self.human and kind == "bowling":
                    self._log_decision("bowling")
                before = len(self.captains[self.human].fallbacks) if team == self.human else 0
                self.captains[team].decide(m, kind)
                if team == self.human and kind == "bowling":
                    e = self.log[-1]
                    e["plan"], e["field"] = m.inn.plan, m.inn.field
                    e["choice"] = m.inn.bowler
                    o = self.orders
                    if o.plan.get(m.inn.bowler) or o.field.get(m.inn.bowler):
                        # The person chose this bowler's plan or field: grade that as its own call,
                        # with the bowler fixed, separately from the choice of bowler.
                        self.log.append({**{k: v for k, v in e.items() if k not in ("choice", "grade")},
                                         "kind": "tactics", "bowler": m.inn.bowler,
                                         "choice": f"{m.inn.plan}|{m.inn.field}"})
                    fb = self.captains[self.human].fallbacks[before:]
                    for inn_no, over, wanted, reason in fb:
                        self.notices.append(f"Over {over + 1}: {m.inn.bowling.display(wanted)} {reason}, "
                                            f"so {m.inn.bowling.display(m.inn.bowler)} bowled it")
                continue
            if len(m.innings) != start_innings:
                return "innings"
            if until is None and bowled >= balls:
                return None
            m.step()
            bowled += 1
        if not self.ended:
            self.ended = True
            if self.on_end:
                self.on_end(m)          # e.g. the World Cup records the result (and any super over)
            self.archive()
            self.winprob.append({"innings": len(m.innings), "ball": m.inn.legal,
                                 "x": round(m.inn.legal / 6 + (m.innings[0].overs if len(m.innings) == 2 else 0), 3),
                                 "p": 1.0 if m.winner == self.human else (0.5 if m.winner == "tie" else 0.0)})
        return "end"

    def archive(self):
        """Save the finished match (full record and the person's decisions) when the server
        sets ARCHIVE_DIR. Written once, at the end of the match."""
        if not ARCHIVE_DIR:
            return
        from cricket_captain import records
        lb = self.lobby
        human_moves = [{k: e.get(k) for k in ("kind", "innings", "over", "ball", "choice", "plan", "field",
                                              "bowler", "batter", "level", "before")} for e in self.log if "choice" in e]
        rec = records.match_record(
            self.match, game_id=self.id, created_at=records.now(), scenario=self.scenario.id,
            seed=lb.seed, conditions=self.conditions.describe(),
            captains={self.human: "person (web game)", self.ai: records.RULES_CAPTAIN},
            toss=lb.toss_record(), cup=({"id": self.cup[0].id, "seed": self.cup[0].seed, "fixture": self.cup[1]}
                                        if self.cup else None),
            code=records.code_version(), simulator_version=records.simulator_version())
        rec["human_decisions"] = human_moves
        rec["notices"] = list(self.notices)
        path = pathlib.Path(ARCHIVE_DIR)
        path.mkdir(parents=True, exist_ok=True)
        with open(path / f"{time.strftime('%Y%m%d-%H%M%S')}-{self.id}.json", "w") as f:
            json.dump(rec, f, indent=1)

    def _log_decision(self, kind, **info):
        m = self.match
        self.log.append({"kind": kind, "innings": len(m.innings), "over": m.inn.over_number,
                         "ball": m.inn.legal, "snapshot": m.clone(), **info})

    # ----- human actions -----

    def pick_batter(self, batter, aggression=None):
        m = self.match
        if not self.needs_human():
            raise ValueError("no batter is needed right now")
        self._log_decision("new_batter")
        level = aggression or self.orders.aggression.get(batter) or self.captains[self.human].auto_aggression(m, batter)
        m.decide("new_batter", batter=batter, aggression=level)
        if aggression:              # an explicit choice stands until changed; otherwise stay on auto
            self.orders.aggression[batter] = aggression
        else:
            self.orders.aggression.setdefault(batter, None)
        self.log[-1]["level"] = level
        self.log[-1]["choice"] = batter

    def set_orders(self, body):
        """Standing orders and mid-over changes from the UI."""
        m, o = self.match, self.orders
        inn = m.inn
        for name, level in (body.get("aggression") or {}).items():
            if level is not None and level not in mx.AGGRESSION:
                raise ValueError(f"aggression must be one of {mx.AGGRESSION}")
            o.aggression[name] = level
            if inn.batting.short == self.human and name in (inn.striker, inn.non_striker):
                live = level or self.captains[self.human].auto_aggression(m, name)
                if inn.aggression.get(name) != live:
                    self._log_decision("aggression", batter=name, before=inn.aggression.get(name))
                    m.command(self.human, aggression={name: live})
                    self.log[-1]["choice"] = live
        if "order" in body:
            order = list(body["order"])
            team = m.teams[self.human]
            if sorted(order) != sorted(team.players):
                raise ValueError("the batting order must list your XI")
            o.order = order
            if inn.batting.short == self.human:
                waiting = [p for p in order if p in inn.yet_to_bat]
                inn.yet_to_bat[:] = waiting
        for over, name in (body.get("bowling_plan") or {}).items():
            over = int(over)
            if name is None:
                o.bowling_plan.pop(over, None)
            else:
                if name not in m.teams[self.human].bowlers:
                    raise ValueError(f"{name} is not one of your bowlers")
                o.bowling_plan[over] = name
        for key, store, allowed in (("plan", o.plan, mx.PLANS), ("field", o.field, mx.FIELDS)):
            for name, value in (body.get(key) or {}).items():
                if value is not None and value not in allowed:
                    raise ValueError(f"{key} must be one of {allowed}")
                store[name] = value
                if inn.bowling.short == self.human and inn.bowler == name and value:
                    m.command(self.human, **{key: value})

    def replan(self):
        """Re-plan the remaining overs of the innings the human is bowling in."""
        m = self.match
        inn = m.inn
        if inn.bowling.short != self.human:
            raise ValueError("you are not bowling")
        start = inn.over_number + (1 if inn.bowler else 0)
        used = {b: inn.overs_bowled(b) + (1 if b == inn.bowler else 0) for b in inn.bowling.bowlers}
        last = inn.bowler or inn.last_bowler
        plan = auto_bowling_plan(self.scenario.human, inn.bowling.players, self.lobby.model, self.conditions.pitch,
                                 inn.overs, start, used, last, keep=self.orders.bowling_plan)
        self.orders.bowling_plan = {o: b for o, b in self.orders.bowling_plan.items() if o < start}
        self.orders.bowling_plan.update(plan)

    def conflicts(self):
        m = self.match
        inn = m.inn
        if inn.bowling.short != self.human:
            return []
        start = inn.over_number + (1 if inn.bowler else 0)
        used = {b: inn.overs_bowled(b) + (1 if b == inn.bowler else 0) for b in inn.bowling.bowlers}
        return sorted(plan_conflicts(self.orders.bowling_plan, used, inn.quota, inn.bowler or inn.last_bowler,
                                     start, inn.overs))

    # ----- captain's report -----
    #
    # Every logged decision is replayed from its snapshot with each option. Options are compared
    # on synced dice (each delivery's luck depends only on its position in the match), first to
    # rank them, then the chosen option against the best and weakest alternatives on fresh dice.
    # A call is only called good or costly when the gap is bigger than MIN_EFFECT and NOISE_MULT
    # standard errors; most single decisions move the win chance by a point or two.

    def start_grading(self):
        """Grade decisions in the background while the match is played."""
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._grade_loop, daemon=True)
            self._worker.start()

    def _grade_loop(self):
        while True:
            if not self._grade_next():
                if self.match.result or time.time() - self.last_active > 1800:
                    return      # done, or the match was abandoned
                time.sleep(0.3)

    def _gradable(self):
        return [e for e in self.log if "choice" in e]

    def _grade_next(self):
        with self._claim:
            todo = [e for e in self._gradable() if "grade" not in e and not e.get("grading")]
            if not todo:
                return False
            e = todo[0]
            e["grading"] = True
        e["grade"] = grade(self, e)
        e["grading"] = False
        return True

    def live_chance(self, entry):
        """The win chance recorded at or just before a decision."""
        p = None
        for w in self.winprob:
            if (w["innings"], w["ball"]) <= (entry["innings"], entry["ball"]):
                p = w["p"]
        return p

    def report_progress(self):
        entries = self._gradable()
        return sum("grade" in e for e in entries) / max(1, len(entries))

    def build_report(self, wait=True):
        """The captain's report once every decision is graded. With wait=False, returns
        {"ready": False, "progress": x} while grading is still running."""
        if self.report is not None:
            return self.report
        if wait:
            while self._grade_next():
                pass
            while any("grade" not in e for e in self._gradable()):
                time.sleep(0.05)
        elif any("grade" not in e for e in self._gradable()):
            self.start_grading()
            return {"ready": False, "progress": round(self.report_progress(), 2)}
        calls = []
        for e in self._gradable():
            g = e["grade"]
            m = e["snapshot"]
            team = m.teams[self.human]
            name = {"aggression": lambda x: x.replace("_", " "),
                    "tactics": lambda x: "{} plan, {} field".format(*x.split("|"))}.get(e["kind"], team.display)
            label = {"bowling": f"Over {e['over'] + 1}: bowled {team.display(e['choice'])}",
                     "tactics": f"Over {e['over'] + 1}: {team.display(e.get('bowler', ''))} with "
                                f"{name(e['choice'])}",
                     "new_batter": f"At {m.inn.runs}/{m.inn.wickets}: sent in {team.display(e['choice'])}",
                     "aggression": f"Over {e['over'] + 1}: set {team.display(e.get('batter', ''))} to "
                                   f"{e['choice'].replace('_', ' ')}"}[e["kind"]]
            calls.append({"kind": e["kind"], "innings": e["innings"], "over": e["over"] + 1, "label": label,
                          "verdict": g["verdict"], "live": g["live"], "n_options": g["n_options"],
                          "chosen": g.get("chosen"),
                          "alt": name(g["alt"]) if g.get("alt") else None, "alt_value": g.get("alt_value"),
                          "gain": g.get("gain"), "gain_se": g.get("gain_se"),
                          "weak": name(g["weak"]) if g.get("weak") else None, "weak_value": g.get("weak_value"),
                          "margin": g.get("margin"), "margin_se": g.get("margin_se")})
        count = {v: sum(c["verdict"] == v for c in calls) for v in ("good", "costly", "close", "settled", "forced")}
        costly = sorted([c for c in calls if c["verdict"] == "costly"], key=lambda c: -c["gain"])
        good = sorted([c for c in calls if c["verdict"] == "good"], key=lambda c: -c["margin"])
        self.report = {
            "ready": True, "result": self.match.result, "winner": self.match.winner, "human": self.human,
            "calls": calls, "n_calls": len(calls), "counts": count,
            "given_away": round(sum(c["gain"] for c in costly), 3),
            "costly_calls": costly[:3], "good_calls": good[:3],
            "rank_rollouts": RANK_ROLLOUTS, "confirm_rollouts": CONFIRM_ROLLOUTS,
            "min_effect": MIN_EFFECT, "settled": SETTLED, "notices": self.notices,
        }
        return self.report


def options_for(entry):
    snap = entry["snapshot"]
    if entry["kind"] == "bowling":
        return snap.inn.legal_bowlers()
    if entry["kind"] == "new_batter":
        waiting = snap.inn.yet_to_bat
        return [entry["choice"]] + [p for p in waiting if p != entry["choice"]][:4]
    if entry["kind"] == "tactics":
        plan, field = entry["choice"].split("|")
        return list(dict.fromkeys([f"{p}|{field}" for p in mx.PLANS] + [f"{plan}|{f}" for f in mx.FIELDS]))
    return list(mx.AGGRESSION)


def rollouts(game, entry, options, n, tag):
    """Outcomes (1 win, 0.5 tie, 0 loss) of n synced futures per option. Rollout i of every
    option meets the same dice, so differences between options are measured precisely.
    Runs in chunks under the game lock, so a live match is never slowed for long."""
    snap, human = entry["snapshot"], game.human
    out = {o: [] for o in options}
    jobs = [(o, i) for o in options for i in range(n)]
    for k in range(0, len(jobs), CHUNK):
        with game.lock:
            for opt, i in jobs[k:k + CHUNK]:
                c = snap.clone(seed=f"report:{tag}:{entry['innings']}:{entry['ball']}:{i}", synced=True)
                caps = game.rollout_captains()
                if entry["kind"] == "bowling":
                    # every bowler with the plan and field used this over: grades the bowler alone
                    c.decide("bowling", bowler=opt, plan=entry.get("plan", "mix"), field=entry.get("field", "balanced"))
                elif entry["kind"] == "tactics":
                    plan, field = opt.split("|")
                    c.decide("bowling", bowler=entry["bowler"], plan=plan, field=field)
                elif entry["kind"] == "new_batter":
                    level = entry.get("level") if opt == entry["choice"] else caps[human].auto_aggression(c, opt)
                    c.decide("new_batter", batter=opt, aggression=level)
                else:
                    c.orders[human].aggression[entry["batter"]] = opt
                    if entry["batter"] in (c.inn.striker, c.inn.non_striker):
                        c.command(human, aggression={entry["batter"]: opt})
                c.play(caps)
                out[opt].append(1.0 if c.winner == human else (0.5 if c.winner == "tie" else 0.0))
        time.sleep(0)   # let a waiting request take the lock
    return out


def paired(a, b):
    """Mean and standard error of a - b over paired rollouts."""
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    mean = sum(d) / n
    var = sum((x - mean) ** 2 for x in d) / max(1, n - 1)
    return mean, math.sqrt(var / n)


def grade(game, entry):
    """Verdict on one decision: settled, forced, good, costly or close."""
    live = game.live_chance(entry)
    options = options_for(entry)
    base = {"live": live, "n_options": len(options)}
    if len(options) < 2:
        return {**base, "verdict": "forced"}
    if live is not None and (live <= SETTLED or live >= 1 - SETTLED):
        return {**base, "verdict": "settled"}
    choice = entry["choice"]
    rank = rollouts(game, entry, options, RANK_ROLLOUTS, "rank")
    others = sorted((o for o in options if o != choice), key=lambda o: -sum(rank[o]))
    alt, weak = others[0], others[-1]
    fresh = rollouts(game, entry, list(dict.fromkeys([choice, alt, weak])), CONFIRM_ROLLOUTS, "confirm")
    mean = {o: sum(v) / len(v) for o, v in fresh.items()}
    gain, gain_se = paired(fresh[alt], fresh[choice])        # > 0: the best alternative was better
    margin, margin_se = paired(fresh[choice], fresh[weak])   # > 0: you beat the weakest option
    if gain > max(MIN_EFFECT, NOISE_MULT * gain_se):
        verdict = "costly"
    elif gain <= gain_se and margin > max(MIN_EFFECT, NOISE_MULT * margin_se):
        verdict = "good"
    else:
        verdict = "close"
    if mean[choice] <= SETTLED and mean[alt] <= SETTLED or mean[choice] >= 1 - SETTLED and mean[alt] >= 1 - SETTLED:
        verdict = "settled"
    r = lambda x: round(x, 3)
    return {**base, "verdict": verdict, "chosen": r(mean[choice]), "alt": alt, "alt_value": r(mean[alt]),
            "gain": r(gain), "gain_se": r(gain_se), "weak": weak, "weak_value": r(mean[weak]),
            "margin": r(margin), "margin_se": r(margin_se)}
