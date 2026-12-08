"""Scenario layer: squads with stats, the AI's team selection, bowling plans,
the toss, a live game with a captain's report."""

import random
import threading
import uuid

from cricket_captain import cricsheet, squads
from cricket_captain import mechanics as mx
from cricket_captain.ballmodel import BallModel
from cricket_captain.engine import DefaultCaptain, Match, Orders, OrdersCaptain, Team, win_probability

_MODELS = {}
_LOCK = threading.Lock()
WINPROB_ROLLOUTS = 150
REPORT_ROLLOUTS = 60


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
    c = model.card(p.name)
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
    def __init__(self, scenario_id, conditions="real", seed=None):
        self.id = uuid.uuid4().hex[:10]
        self.scenario = squads.SCENARIOS[scenario_id]
        self.seed = seed if seed is not None else random.randrange(1_000_000)
        rng = random.Random(f"lobby:{self.seed}")
        c = self.scenario.conditions
        if conditions == "random":
            c = squads.Conditions(c.venue, rng.choice(list(squads.PITCHES)), rng.choice(["none", "none", "heavy"]),
                                  "Conditions drawn at random for this match")
        self.conditions = c
        self.model = model_for(self.scenario)
        self.ai_xi = ai_pick_xi(self.scenario.opponent, self.model, c.pitch)
        self.suggested_xi = ai_pick_xi(self.scenario.human, self.model, c.pitch)
        self.toss = None            # {"won": bool, "call": str, "coin": str, "ai_choice": str|None}
        self.sheet = None

    def setup_json(self):
        sc, m = self.scenario, self.model
        return {
            "lobby": self.id, "title": sc.title, "subtitle": sc.subtitle, "seed": self.seed,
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

    def start(self, choice=None):
        if not self.sheet or not self.toss:
            raise ValueError("pick your XI and do the toss first")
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
        self.lock = threading.Lock()
        self.report = None
        self.report_progress = 0.0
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
                    self.log[-1]["choice"] = m.inn.bowler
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
        self.winprob.append({"innings": len(m.innings), "ball": m.inn.legal,
                             "x": round(m.inn.legal / 6 + (m.innings[0].overs if len(m.innings) == 2 else 0), 3),
                             "p": 1.0 if m.winner == self.human else (0.5 if m.winner == "tie" else 0.0)})
        return "end"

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
        self.orders.aggression.setdefault(batter, None)
        self.log[-1]["choice"] = batter
        self.log[-1]["level"] = level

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

    def build_report(self):
        if self.report is not None:
            return self.report
        entries = [e for e in self.log if "choice" in e][:40]
        out = []
        for i, e in enumerate(entries):
            ranking = evaluate(self, e, n=REPORT_ROLLOUTS)          # pick the best option...
            self.report_progress = (i + 1) / max(1, len(entries))
            if not ranking or e["choice"] not in ranking:
                continue
            best = max(ranking, key=ranking.get)
            # ...then measure chosen and best on fresh futures, so the best is not flattered by noise
            values = evaluate(self, e, n=2 * REPORT_ROLLOUTS, only={e["choice"], best}, tag="confirm")
            chosen = values[e["choice"]]
            if best == e["choice"] or values[best] <= chosen:
                best = e["choice"]
            m = e["snapshot"]
            team = m.teams[self.human]
            label = {"bowling": f"Over {e['over'] + 1}: bowled {team.display(e['choice'])}",
                     "new_batter": f"After {m.inn.wickets} down: sent in {team.display(e['choice'])}",
                     "aggression": f"Over {e['over'] + 1}: set {team.display(e.get('batter', ''))} to "
                                   f"{e['choice'].replace('_', ' ')}"}[e["kind"]]
            alt = {"bowling": team.display, "new_batter": team.display,
                   "aggression": lambda x: x.replace("_", " ")}[e["kind"]](best)
            out.append({"kind": e["kind"], "innings": e["innings"], "over": e["over"] + 1, "label": label,
                        "chosen": round(chosen, 3), "best": alt, "best_value": round(values[best], 3),
                        "cost": round(values[best] - chosen, 3), "n_options": len(values)})
        matched = sum(1 for x in out if x["cost"] <= 0.03)
        self.report = {
            "result": self.match.result, "winner": self.match.winner, "human": self.human,
            "calls": out, "matched_best": matched, "n_calls": len(out),
            "given_away": round(sum(x["cost"] for x in out), 3),
            "best_calls": sorted([x for x in out if x["cost"] <= 0.03 and x["n_options"] > 1],
                                 key=lambda x: -x["chosen"])[:3],
            "costly_calls": [x for x in sorted(out, key=lambda x: -x["cost"]) if x["cost"] > 0.03][:3],
            "rollouts": REPORT_ROLLOUTS, "notices": self.notices,
        }
        return self.report


def evaluate(game, entry, n=REPORT_ROLLOUTS, only=None, tag="rank"):
    """Win chance for each option at a logged decision, with common random numbers."""
    snap = entry["snapshot"]
    human = game.human
    options = []
    if entry["kind"] == "bowling":
        options = snap.inn.legal_bowlers()
    elif entry["kind"] == "new_batter":
        waiting = snap.inn.yet_to_bat
        options = [entry["choice"]] + [p for p in waiting if p != entry["choice"]][:4]
    elif entry["kind"] == "aggression":
        options = list(mx.AGGRESSION)
    if only:
        options = [o for o in options if o in only]
    values = {}
    for opt in options:
        total = 0.0
        for i in range(n):
            c = snap.clone(seed=f"report:{tag}:{entry['innings']}:{entry['ball']}:{i}")
            caps = game.rollout_captains()
            if entry["kind"] == "bowling":
                cap = caps[human]
                c.decide("bowling", bowler=opt, plan=c.orders[human].plan.get(opt) or cap.plan_for(c, opt),
                         field=c.orders[human].field.get(opt) or cap.field_for(c))
            elif entry["kind"] == "new_batter":
                level = entry.get("level") if opt == entry["choice"] else caps[human].auto_aggression(c, opt)
                c.decide("new_batter", batter=opt, aggression=level)
            else:
                c.orders[human].aggression[entry["batter"]] = opt
                if entry["batter"] in (c.inn.striker, c.inn.non_striker):
                    c.command(human, aggression={entry["batter"]: opt})
            c.play(caps)
            total += 1.0 if c.winner == human else (0.5 if c.winner == "tie" else 0.0)
        values[opt] = total / n
    return values
