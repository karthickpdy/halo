"""T20 match engine: rules, standing orders, decision points and captains.

Decisions (who makes them):
  bowling     fielding captain, start of every over: bowler + plan + field
  batting     batting captain, start of every over: aggression for both batters
  new_batter  batting captain, after each wicket: who comes in, and how they play

A human never has to answer these: `OrdersCaptain` answers from the team's
standing orders (batting order, bowling plan, aggression per batter), which the
UI edits at any time. Mid-over changes go through `command(...)`. A model gets
the same decisions as JSON.
"""

import copy
import hashlib
import math
import random
from dataclasses import dataclass, field
from typing import Optional

from cricket_captain import mechanics as mx
from cricket_captain.ballmodel import RUNS, phase_of

RUN_VALUES = {"0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "6": 6}
OUTCOMES = ("0", "1", "2", "3", "4", "6", "W", "bye")
LEVEL = {a: i for i, a in enumerate(mx.AGGRESSION)}
SPIN = ("off", "leg", "slo", "lwr")


@dataclass
class Team:
    name: str
    short: str
    players: list                       # the XI in batting order
    bowlers: list                       # bowling options
    keeper: Optional[str] = None
    attrs: dict = field(default_factory=dict)       # name -> squads.Player (may be empty)
    roles: dict = field(default_factory=dict)       # name -> batting role
    bowl_roles: dict = field(default_factory=dict)  # name -> tuple of phases
    color: str = "#5D7064"
    ink: str = "#FFFFFF"

    def hand(self, name):
        a = self.attrs.get(name)
        return a.bat if a else None

    def style(self, name):
        a = self.attrs.get(name)
        return a.bowl if a else None

    def display(self, name):
        a = self.attrs.get(name)
        return a.full if a else name


@dataclass
class Orders:
    """A captain's standing orders. A missing entry means 'let the AI decide this'."""
    aggression: dict = field(default_factory=dict)   # batter -> level
    order: list = field(default_factory=list)        # preferred batting order
    bowling_plan: dict = field(default_factory=dict) # over index -> bowler
    plan: dict = field(default_factory=dict)         # bowler -> plan
    field: dict = field(default_factory=dict)        # bowler -> field


@dataclass
class BatterCard:
    name: str
    position: int
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    dismissal: Optional[str] = None


@dataclass
class BowlerCard:
    name: str
    balls: int = 0
    runs: int = 0
    wickets: int = 0
    maidens: int = 0
    wides: int = 0
    noballs: int = 0
    dots: int = 0

    @property
    def overs(self):
        return f"{self.balls // 6}" + (f".{self.balls % 6}" if self.balls % 6 else "")


@dataclass
class Delivery:
    innings: int
    over: int
    ball: int
    bowler: str
    batter: str
    outcome: str             # 0 1 2 3 4 6 W wd nb bye
    runs: int
    score: int
    wickets: int
    text: str
    player_out: Optional[str] = None
    free_hit: bool = False
    tags: tuple = ()         # "dropped", "overthrow", "milestone"


class BallDice:
    """Cheap generator for synced clones: reseeded at every delivery (splitmix64), so the
    dice depend only on the position in the match. Supports what a delivery draws."""
    MASK = (1 << 64) - 1

    def __init__(self, base):
        self.base = base
        self.state = base

    def seed(self, key):
        self.state = (self.base ^ key) & self.MASK

    def random(self):
        self.state = z = (self.state + 0x9E3779B97F4A7C15) & self.MASK
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & self.MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & self.MASK
        return ((z ^ (z >> 31)) >> 11) / 9007199254740992.0

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]


class Innings:
    def __init__(self, number, batting, bowling, overs, target=None, order=None):
        self.number, self.batting, self.bowling = number, batting, bowling
        self.overs, self.target = overs, target
        self.quota = math.ceil(overs / 5)
        self.runs = self.wickets = self.legal = self.extras = 0
        self.cards = {}
        self.bowl_cards = {}
        self.yet_to_bat = list(order or batting.players)
        self.striker = self._bring_in(self.yet_to_bat.pop(0))
        self.non_striker = self._bring_in(self.yet_to_bat.pop(0))
        self.aggression = {}
        self.bowler = None
        self.last_bowler = None
        self.plan = "mix"
        self.last_plan = None
        self.field = "balanced"
        self.free_hit = False
        self.since_legal = 0        # wides and no-balls since the last legal ball (keys synced dice)
        self.over_conceded = 0
        self.over_wickets = 0
        self.overs_log = []
        self.fow = []
        self.partnership = [0, 0]   # runs, balls
        self.done = False

    def _bring_in(self, name):
        self.cards[name] = BatterCard(name, len(self.cards) + 1)
        return name

    @property
    def over_number(self):
        return self.legal // 6

    @property
    def overs_str(self):
        return f"{self.legal // 6}.{self.legal % 6}"

    @property
    def balls_left(self):
        return self.overs * 6 - self.legal

    @property
    def need(self):
        return None if self.target is None else self.target - self.runs

    @property
    def phase(self):
        return phase_of(self.over_number, self.overs)

    def overs_bowled(self, name):
        card = self.bowl_cards.get(name)
        return card.balls // 6 if card else 0

    def bowler_status(self, name):
        if name not in self.bowling.players:
            return "not in the XI"
        if name == self.last_bowler:
            return "bowled the last over"
        if self.overs_bowled(name) >= self.quota:
            return f"has bowled the maximum {self.quota} overs"
        return None

    def legal_bowlers(self):
        options = [b for b in self.bowling.bowlers if self.bowler_status(b) is None]
        if not options:
            options = [p for p in self.bowling.players if self.bowler_status(p) is None]
        return options

    def summary(self):
        return f"{self.batting.short} {self.runs}/{self.wickets} ({self.overs_str} ov)"


class Match:
    def __init__(self, model, batting_first, fielding_first, overs=20, overs_second=None,
                 target=None, seed=None, title="", venue="", pitch="slow", dew="none",
                 orders=None, form=True, baseline_pitch=None, wickets=10, synced=False):
        self.model = model
        self.wickets = wickets      # wickets that end an innings (2 in a super over)
        self.teams = {batting_first.short: batting_first, fielding_first.short: fielding_first}
        self.overs_second = overs_second or overs
        self.target_override = target
        self.title, self.venue, self.pitch, self.dew = title, venue, pitch, dew
        self.baseline_pitch = baseline_pitch or pitch   # the conditions the ratings' scoring level reflects
        self.rng = random.Random(seed)
        self.orders = orders or {}
        self.form = {}
        for team in self.teams.values():
            for p in team.players:
                self.form[p] = ((math.exp(self.rng.gauss(0, mx.FORM_SD)),
                                 math.exp(self.rng.gauss(0, mx.FORM_SD))) if form else (None, None))
        self.innings = [Innings(1, batting_first, fielding_first, overs, order=self._order_for(batting_first))]
        self.pending = []
        self.events = []
        self.record = True
        self.dice = None            # when set, each delivery's dice depend only on (dice, innings, ball)
        if synced:                  # same seed, same luck ball for ball, whatever the captains decide
            self._sync_dice(seed)
        self.result = None
        self.winner = None
        self._probs = {}
        self._start_over()

    def _order_for(self, team):
        o = self.orders.get(team.short)
        if o and o.order:
            first = [p for p in o.order if p in team.players]
            return first + [p for p in team.players if p not in first]
        return list(team.players)

    @property
    def inn(self):
        return self.innings[-1]

    # ---------- decisions ----------

    def _start_over(self):
        inn = self.inn
        self.pending += [("bowling", inn.bowling.short), ("batting", inn.batting.short)]

    def decision(self):
        return self.pending[0] if self.pending else None

    def decide(self, kind, bowler=None, plan=None, field=None, aggression=None, batter=None):
        """aggression: for 'batting' a dict batter -> level; for 'new_batter' one level."""
        if not self.pending or self.pending[0][0] != kind:
            raise ValueError(f"no {kind} decision is pending (pending: {self.decision()})")
        inn = self.inn
        if kind == "bowling":
            status = inn.bowler_status(bowler) if bowler else "no bowler given"
            if status:
                raise ValueError(f"{inn.bowling.display(bowler) if bowler else 'bowler'} cannot bowl: {status}")
            if bowler not in inn.legal_bowlers():
                raise ValueError(f"{bowler} is not a bowling option while specialists remain")
            plan, field = plan or "mix", field or "balanced"
            if plan not in mx.PLANS:
                raise ValueError(f"plan must be one of {mx.PLANS}")
            if field not in mx.FIELDS:
                raise ValueError(f"field must be one of {mx.FIELDS}")
            inn.bowler, inn.plan, inn.field = bowler, plan, field
            inn.bowl_cards.setdefault(bowler, BowlerCard(bowler))
            inn.over_conceded = inn.over_wickets = 0
        elif kind == "batting":
            for name, level in (aggression or {}).items():
                if level not in mx.AGGRESSION:
                    raise ValueError(f"aggression must be one of {mx.AGGRESSION}")
                if name in (inn.striker, inn.non_striker):
                    inn.aggression[name] = level
        elif kind == "new_batter":
            if batter not in inn.yet_to_bat:
                raise ValueError(f"{batter} is not waiting to bat")
            level = aggression or "balanced"
            if level not in mx.AGGRESSION:
                raise ValueError(f"aggression must be one of {mx.AGGRESSION}")
            inn.yet_to_bat.remove(batter)
            name = inn._bring_in(batter)
            inn.aggression[name] = level
            inn.partnership = [0, 0]
            if inn.striker is None:
                inn.striker = name
            else:
                inn.non_striker = name
        self.pending.pop(0)

    def command(self, team, aggression=None, plan=None, field=None):
        """Mid-over change by `team`, effective from the next ball."""
        inn = self.inn
        if aggression:
            if team != inn.batting.short:
                raise ValueError("only the batting side sets aggression")
            for name, level in aggression.items():
                if level not in mx.AGGRESSION:
                    raise ValueError(f"aggression must be one of {mx.AGGRESSION}")
                if name in (inn.striker, inn.non_striker):
                    inn.aggression[name] = level
        if plan or field:
            if team != inn.bowling.short:
                raise ValueError("only the fielding side sets the plan and field")
            if plan and plan not in mx.PLANS:
                raise ValueError(f"plan must be one of {mx.PLANS}")
            if field and field not in mx.FIELDS:
                raise ValueError(f"field must be one of {mx.FIELDS}")
            inn.plan = plan or inn.plan
            inn.field = field or inn.field

    # ---------- probabilities ----------

    def ball_probs(self, batter, bowler, free_hit=False, aggression=None, plan=None, field=None,
                   visible=False):
        """visible=True leaves out the hidden form on the day: what a captain can know."""
        inn = self.inn
        card = inn.cards.get(batter)
        role = inn.batting.roles.get(batter)
        position = card.position if card else len(inn.cards) + 1
        if batter not in self.model.usual_pos and role == "tail":
            position = 10
        balls = card.balls if card else 0
        aggression = aggression or inn.aggression.get(batter, "balanced")
        plan, field = plan or inn.plan, field or inn.field
        phase = inn.phase
        bowl_style = inn.bowling.style(bowler)
        bowl_is_spin = (bowl_style in SPIN) if bowl_style else None
        repeat_plan = (plan != "mix" and inn.last_plan == plan)
        b_state = (0 if balls < 5 else 1 if balls < 6 else 2 if balls < 10 else
                   3 if balls < 12 else 4 if balls < 15 else 5 if balls < 20 else 6)
        key = (batter, bowler, inn.number, phase, position, role, b_state,
               aggression, plan, field, repeat_plan, free_hit, visible)
        p = self._probs.get(key)
        if p is None:
            base = self.model.base_probs(batter, bowler, inn.number - 1, phase, position, balls,
                                         bowl_is_spin=bowl_is_spin)
            knobs = mx.modifiers(
                aggression=aggression, plan=plan, field=field,
                bowl_style=bowl_style, bat_hand=inn.batting.hand(batter),
                pitch=self.pitch, phase=phase, innings=inn.number - 1, dew=self.dew,
                bat_form=None if visible else self.form.get(batter, (None, None))[0],
                bowl_form=None if visible else self.form.get(bowler, (None, None))[1],
                baseline_pitch=self.baseline_pitch,
                balls_faced=balls, batter_role=role, repeat_plan=repeat_plan)
            if free_hit:
                knobs.append((1, 1, 1, 1, 1, 1, self.model.run_out_share(), 1))
            p = mx.combine(base, knobs)
            self._probs[key] = p
        return p

    def extras_probs(self, bowler, plan):
        wd, nb = self.model.extras_probs(bowler, self.inn.phase)
        wd *= mx.PLAN_WIDES[plan]
        if self.dew == "heavy" and self.inn.number == 2:
            wd *= mx.DEW_WIDES
        return wd, nb

    def expected_over(self, bowler, aggression=None, plan=None, field=None, batters=None):
        """(expected runs, chance of at least one wicket) for an over against `batters`
        (default: the current pair). aggression: a level or a dict batter -> level."""
        inn = self.inn
        pair = batters or [b for b in (inn.striker, inn.non_striker) if b]
        rpb = w = 0.0
        for b in pair:
            agg = aggression.get(b) if isinstance(aggression, dict) else aggression
            p = self.ball_probs(b, bowler, aggression=agg, plan=plan, field=field, visible=True)
            rpb += sum(p[k] * RUNS[x] for k, x in enumerate(OUTCOMES)) / len(pair)
            w += p[6] / len(pair)
        wd, nb = self.extras_probs(bowler, plan or inn.plan)
        return round(6 * (rpb + wd + nb), 1), round(1 - (1 - w) ** 6, 2)

    def sample(self, p):
        x = self.rng.random()
        for k, out in enumerate(OUTCOMES):
            x -= p[k]
            if x < 0:
                return out
        return "0"

    # ---------- one delivery ----------

    def step(self):
        if self.result:
            raise ValueError("match is over")
        if self.pending:
            raise ValueError(f"decision pending: {self.decision()}")
        inn = self.inn
        if self.dice is not None:
            self.rng.seed((inn.number << 20) ^ (inn.legal << 8) ^ inn.since_legal)
        rng = self.rng
        bowler = inn.bowl_cards[inn.bowler]
        bat = inn.cards[inn.striker]
        over, free_hit = inn.over_number, inn.free_hit
        p_wide, p_nb = self.extras_probs(inn.bowler, inn.plan)
        x = rng.random()

        if x < p_wide + p_nb:
            inn.since_legal += 1
        else:
            inn.since_legal = 0

        if x < p_wide:
            inn.runs += 1
            inn.extras += 1
            bowler.runs += 1
            bowler.wides += 1
            inn.over_conceded += 1
            self._log(inn, over, bat.name, "wd", 1, "wide")
            return self._check_end(inn)

        if x < p_wide + p_nb:
            out = self.sample(self.ball_probs(bat.name, inn.bowler, free_hit=True))
            r = RUN_VALUES.get(out, 0)
            self._bat_runs(inn, bat, r)
            bat.balls += 1
            inn.runs += 1 + r
            inn.extras += 1
            bowler.runs += 1 + r
            bowler.noballs += 1
            inn.over_conceded += 1 + r
            inn.free_hit = True
            self._log(inn, over, bat.name, "nb", 1 + r,
                      "no-ball" + (f", {r} off the bat" if r else "") + ". Free hit next")
            if r % 2:
                inn.striker, inn.non_striker = inn.non_striker, inn.striker
            return self._check_end(inn)

        out = self.sample(self.ball_probs(bat.name, inn.bowler, free_hit=free_hit))
        inn.free_hit = False
        inn.legal += 1
        inn.partnership[1] += 1
        bowler.balls += 1
        bat.balls += 1
        if out == "W":
            kind = "run out" if free_hit else self._wicket_kind(inn)
            if kind == "caught" and rng.random() < mx.CHANCE["drop"]:
                fielder = self._fielder(inn)
                r = 1 if rng.random() < 0.4 else 0
                self._bat_runs(inn, bat, r)
                inn.runs += r
                bowler.runs += r
                inn.over_conceded += r
                bowler.dots += r == 0
                self._log(inn, over, bat.name, str(r), r,
                          f"DROPPED! {inn.batting.display(bat.name)} put down by "
                          f"{inn.bowling.display(fielder)}", tags=("dropped",))
                if r % 2:
                    inn.striker, inn.non_striker = inn.non_striker, inn.striker
                return self._over_end(inn, over, bowler)
            victim = inn.striker
            if kind == "run out" and rng.random() < 0.35:
                victim = inn.non_striker
            text = self._dismissal(kind, inn)
            inn.cards[victim].dismissal = text
            inn.wickets += 1
            inn.over_wickets += 1
            bowler.dots += 1
            if kind != "run out":
                bowler.wickets += 1
            inn.fow.append({"score": inn.runs, "wicket": inn.wickets, "player": victim,
                            "over": inn.overs_str})
            if victim == inn.striker:
                inn.striker = None
            else:
                inn.non_striker = None
            card = inn.cards[victim]
            self._log(inn, over, bat.name, "W", 0,
                      f"OUT! {inn.batting.display(victim)} {text}, {card.runs} ({card.balls})",
                      player_out=victim, free_hit=free_hit)
            if inn.wickets < self.wickets and inn.yet_to_bat and not self._innings_complete(inn):
                self.pending.insert(0, ("new_batter", inn.batting.short))
        elif out == "bye":
            inn.runs += 1
            inn.extras += 1
            inn.partnership[0] += 1
            bowler.dots += 1
            self._log(inn, over, bat.name, "bye", 1, "leg bye, 1 run", free_hit=free_hit)
            inn.striker, inn.non_striker = inn.non_striker, inn.striker
        else:
            r = RUN_VALUES[out]
            extra = 0
            tags = ()
            if r in (1, 2) and rng.random() < mx.CHANCE["overthrow"]:
                extra = 4 if rng.random() < 0.5 else 1
                tags = ("overthrow",)
            before = bat.runs
            self._bat_runs(inn, bat, r + extra)
            inn.runs += r + extra
            bowler.runs += r + extra
            inn.over_conceded += r + extra
            if r == 0:
                bowler.dots += 1
            words = {0: "no run", 1: "1 run", 2: "2 runs", 3: "3 runs", 4: "FOUR", 6: "SIX"}[r]
            if extra:
                words += f", and {extra} overthrow{'s' if extra > 1 else ''}"
            for mark in (50, 100):
                if before < mark <= bat.runs:
                    words += f". {mark} for {inn.batting.display(bat.name)}"
                    tags = tags + ("milestone",)
            self._log(inn, over, bat.name, out, r + extra, words, free_hit=free_hit, tags=tags)
            if (r + extra) % 2:
                inn.striker, inn.non_striker = inn.non_striker, inn.striker
        return self._over_end(inn, over, bowler)

    def _over_end(self, inn, over, bowler):
        if inn.legal % 6 == 0 and inn.bowler is not None:
            if inn.over_conceded == 0:
                bowler.maidens += 1
            inn.overs_log.append({"over": over + 1, "bowler": inn.bowler, "runs": inn.over_conceded,
                                  "wickets": inn.over_wickets, "score": inn.runs,
                                  "total_wickets": inn.wickets})
            inn.striker, inn.non_striker = inn.non_striker, inn.striker
            inn.last_bowler, inn.bowler = inn.bowler, None
            inn.last_plan = inn.plan
        return self._check_end(inn)

    def _bat_runs(self, inn, card, r):
        card.runs += r
        card.fours += r == 4
        card.sixes += r == 6
        inn.partnership[0] += r

    def _wicket_kind(self, inn):
        """Dismissal type: league mix, shifted by aggression, bowler type and plan."""
        weights = dict(self.model.wicket_kinds)
        agg = inn.aggression.get(inn.striker, "balanced")
        spin = inn.bowling.style(inn.bowler) in SPIN
        if agg == "rotate":
            weights["run out"] = weights.get("run out", 0.07) * 1.6
        elif agg in ("attack", "hit_out"):
            weights["run out"] = weights.get("run out", 0.07) * 1.3
            if spin:
                weights["stumped"] = weights.get("stumped", 0.02) * 2.5
        if inn.bowling.style(inn.bowler) and not spin:
            weights["stumped"] = weights.get("stumped", 0.02) * 0.2
        if inn.plan == "stumps":
            for k in ("bowled", "lbw"):
                weights[k] = weights.get(k, 0.1) * 1.3
        x = self.rng.random() * sum(weights.values())
        for kind, w in weights.items():
            x -= w
            if x < 0:
                return kind
        return "caught"

    def _fielder(self, inn):
        return self.rng.choice([p for p in inn.bowling.players if p != inn.bowler])

    def _dismissal(self, kind, inn):
        d = inn.bowling.display
        bowler = d(inn.bowler)
        keeper = d(inn.bowling.keeper) if inn.bowling.keeper else "the keeper"
        if kind == "caught":
            return f"c {d(self._fielder(inn))} b {bowler}"
        if kind == "caught and bowled":
            return f"c & b {bowler}"
        if kind == "stumped":
            return f"st {keeper} b {bowler}"
        if kind == "run out":
            return f"run out ({d(self._fielder(inn))})"
        if kind == "lbw":
            return f"lbw b {bowler}"
        if kind == "hit wicket":
            return f"hit wicket b {bowler}"
        return f"b {bowler}"

    def _log(self, inn, over, batter, outcome, runs, words, player_out=None, free_hit=False, tags=()):
        if not self.record:
            return
        ball = inn.legal % 6 if outcome in ("wd", "nb") else (inn.legal - 1) % 6 + 1
        self.events.append(Delivery(
            inn.number, over, ball, inn.bowler, batter, outcome, runs, inn.runs, inn.wickets,
            f"{over}.{ball} {inn.bowling.display(inn.bowler)} to {inn.batting.display(batter)}: {words}",
            player_out, free_hit, tags))

    def _innings_complete(self, inn):
        return (inn.legal >= inn.overs * 6 or inn.wickets >= self.wickets
                or (inn.target is not None and inn.runs >= inn.target)
                or (inn.striker is None and not inn.yet_to_bat)
                or (inn.non_striker is None and not inn.yet_to_bat))

    def _check_end(self, inn):
        if not self._innings_complete(inn):
            if inn.bowler is None and not any(k == "bowling" for k, _ in self.pending):
                self._start_over()
            return
        inn.done = True
        if inn.bowler is not None and inn.legal % 6:
            inn.overs_log.append({"over": inn.over_number + 1, "bowler": inn.bowler,
                                  "runs": inn.over_conceded, "wickets": inn.over_wickets,
                                  "score": inn.runs, "total_wickets": inn.wickets})
        self.pending = []
        if inn.number == 1:
            target = self.target_override or inn.runs + 1
            second = inn.bowling
            self.innings.append(Innings(2, second, inn.batting, self.overs_second, target,
                                        order=self._order_for(second)))
            self._start_over()
            return
        if inn.runs >= inn.target:
            self.winner = inn.batting.short
            left = inn.balls_left
            self.result = (f"{inn.batting.name} won by {10 - inn.wickets} wickets"
                           + (f" ({left} balls left)" if left else ""))
        elif inn.runs == inn.target - 1:
            self.winner, self.result = "tie", "Match tied"
        else:
            self.winner = inn.bowling.short
            margin = inn.target - 1 - inn.runs
            self.result = f"{inn.bowling.name} won by {margin} run{'s' if margin != 1 else ''}"

    # ---------- driving ----------

    def play(self, captains, stop_for=(), stop_at_over_end=False, max_balls=None):
        """Resolve decisions with `captains` and bowl until a team in `stop_for` must
        decide, the match ends, an over ends (optional) or `max_balls` deliveries pass."""
        start = (len(self.innings), self.inn.legal)
        balls = 0
        while not self.result:
            d = self.decision()
            if d:
                kind, team = d
                if team in stop_for:
                    return d
                if stop_at_over_end and kind == "bowling" and (len(self.innings), self.inn.legal) != start:
                    return d
                captains[team].decide(self, kind)
                continue
            if max_balls is not None and balls >= max_balls:
                return None
            self.step()
            balls += 1
        return None

    def _sync_dice(self, seed):
        base = int.from_bytes(hashlib.blake2b(str(seed).encode(), digest_size=8).digest(), "big")
        self.rng = BallDice(base & ~((1 << 24) - 1))
        self.dice = base

    def clone(self, seed=None, synced=False):
        """A copy to play on. With synced=True every delivery's dice are keyed to its position in
        the match, so two clones given the same seed meet the same luck ball for ball even after
        different decisions (common random numbers for comparing options)."""
        c = copy.copy(self)
        memo = {id(t): t for t in self.teams.values()}
        memo[id(self.model)] = self.model
        c.innings = copy.deepcopy(self.innings, memo)
        c.orders = copy.deepcopy(self.orders)
        c.pending = list(self.pending)
        c.events = []
        c.record = False
        if synced:
            c._sync_dice(seed)
        else:
            c.rng = random.Random(seed)
            c.dice = None
        return c


# ---------- captains ----------

class Captain:
    def decide(self, match, kind):
        if kind == "bowling":
            bowler, plan, field = self.bowling(match)
            match.decide("bowling", bowler=bowler, plan=plan, field=field)
        elif kind == "batting":
            match.decide("batting", aggression=self.batting(match))
        else:
            batter, level = self.new_batter(match)
            match.decide("new_batter", batter=batter, aggression=level)


WICKET_RUNS = 8.0


def par_rate(match):
    """Runs per over a typical side scores over the remaining overs."""
    inn, m = match.inn, match.model
    if not inn.balls_left:
        return 0.0
    total = 0.0
    for ball in range(inn.legal, inn.overs * 6):
        p = m.league[inn.number - 1][phase_of(ball // 6, inn.overs)]
        total += p[1] + 2 * p[2] + 3 * p[3] + 4 * p[4] + 6 * p[5] + p[7]
    return 6 * total / inn.balls_left


def shift(level, by):
    return mx.AGGRESSION[max(0, min(len(mx.AGGRESSION) - 1, LEVEL[level] + by))]


class DefaultCaptain(Captain):
    """A sensible rule-based captain: the AI opponent, every 'auto' choice and the rollout policy."""

    # ----- bowling -----
    def bowler_cost(self, match, name, plan=None, field=None):
        inn = match.inn
        cost = 0.0
        for b in (inn.striker, inn.non_striker):
            if b is None:
                continue
            p = match.ball_probs(b, name, plan=plan or self.plan_for(match, name),
                                 field=field or self.field_for(match), visible=True)
            rpb = p[1] + 2 * p[2] + 3 * p[3] + 4 * p[4] + 6 * p[5] + p[7]
            cost += 3 * rpb - 3 * p[6] * WICKET_RUNS
        return cost

    def plan_for(self, match, name):
        """Typical bowling is already in the data: 'mix'."""
        return "mix"

    def field_for(self, match):
        """Typical fields are already in the data; deviate only in a lopsided chase."""
        inn = match.inn
        f = "balanced"
        if inn.target is not None and inn.need is not None and inn.balls_left:
            rrr = 6 * inn.need / inn.balls_left
            if rrr > 12:
                f = "attacking"
            elif rrr < 7:
                f = "defensive"
        return f

    def choose_bowler(self, match, options=None):
        inn = match.inn
        options = options or inn.legal_bowlers()
        overs_after = inn.overs - inn.over_number - 1
        roles = inn.bowling.bowl_roles
        phase_name = ("powerplay", "middle", "death")[inn.phase]

        def death_rank(name):
            return (0 if "death" in roles.get(name, ()) else 1, self.bowler_cost(match, name, "wide", "defensive"))

        death_best = sorted(inn.bowling.bowlers, key=death_rank)[:2]

        def capacity_after(name):
            return sum(inn.quota - inn.overs_bowled(b) - (b == name) for b in inn.bowling.bowlers)

        def score(name):
            s = self.bowler_cost(match, name)
            if phase_name in roles.get(name, ()):
                s -= 1.5
            if inn.phase < 2 and name in death_best and inn.quota - inn.overs_bowled(name) <= 2:
                s += 4.0
            if capacity_after(name) < overs_after:
                s += 50.0
            return s

        return min(options, key=score)

    def bowling(self, match):
        name = self.choose_bowler(match)
        return name, self.plan_for(match, name), self.field_for(match)

    # ----- batting -----
    def auto_aggression(self, match, name):
        """'balanced' is what a typical side does in this phase (it is in the data).
        Deviate for the role at the death, a collapse, the last overs or the chase."""
        inn = match.inn
        role = inn.batting.roles.get(name, "anchor")
        base = "balanced"
        if role == "tail":
            base = "rotate" if inn.phase < 2 else "balanced"
        elif role == "finisher" and inn.phase == 2:
            base = "attack"
        wickets_left = 10 - inn.wickets
        overs_left = inn.balls_left / 6
        if wickets_left <= 3 and overs_left > 4:
            base = shift(base, -1)
        if inn.target is not None and inn.balls_left:
            rrr = inn.need / overs_left
            par = par_rate(match)
            if rrr > par + 3.0:
                base = shift(base, 2)
            elif rrr > par + 1.2:
                base = shift(base, 1)
            elif rrr < par - 2.5:
                base = shift(base, -1)
        elif overs_left <= 2 and wickets_left >= 3:
            base = shift(base, 1)
        return base

    def batting(self, match):
        inn = match.inn
        return {b: self.auto_aggression(match, b) for b in (inn.striker, inn.non_striker) if b}

    def choose_batter(self, match):
        inn = match.inn
        if inn.over_number >= 6 and inn.bowler:
            style = inn.bowling.style(inn.bowler)
            for name in inn.yet_to_bat[:3]:
                if inn.batting.roles.get(name) == "floater" and \
                        mx.matchup_text(style, inn.batting.hand(name)).startswith("turning in"):
                    return name
        return inn.yet_to_bat[0]

    def new_batter(self, match):
        name = self.choose_batter(match)
        return name, self.auto_aggression(match, name)


class OrdersCaptain(DefaultCaptain):
    """Answers decisions from the team's standing orders in match.orders; anything
    left on auto falls back to the default captain."""

    def __init__(self, team):
        self.team = team
        self.fallbacks = []         # (innings, over, wanted bowler, reason)

    def orders(self, match):
        return match.orders.setdefault(self.team, Orders())

    def bowling(self, match):
        inn, o = match.inn, self.orders(match)
        wanted = o.bowling_plan.get(inn.over_number)
        if wanted and wanted in inn.legal_bowlers():
            name = wanted
        else:
            name = self.choose_bowler(match)
            if wanted and match.record:
                self.fallbacks.append((inn.number, inn.over_number, wanted,
                                       inn.bowler_status(wanted) or "not available"))
        return name, o.plan.get(name) or self.plan_for(match, name), o.field.get(name) or self.field_for(match)

    def batting(self, match):
        inn, o = match.inn, self.orders(match)
        return {b: o.aggression.get(b) or self.auto_aggression(match, b)
                for b in (inn.striker, inn.non_striker) if b}

    def new_batter(self, match):
        inn, o = match.inn, self.orders(match)
        name = next((p for p in o.order if p in inn.yet_to_bat), inn.yet_to_bat[0])
        return name, o.aggression.get(name) or self.auto_aggression(match, name)


class ScriptedCaptain(DefaultCaptain):
    """Repeats a real match's bowling changes and batting order (replay checks)."""

    def __init__(self, bowling_plan, batting_order):
        self.bowling_plan = bowling_plan
        self.batting_order = batting_order
        self.deviations = 0

    def bowling(self, match):
        inn = match.inn
        name = self.bowling_plan.get(inn.over_number)
        if name and name in inn.legal_bowlers():
            return name, "mix", "balanced"
        self.deviations += 1
        return super().bowling(match)

    def neutral(self, match):
        """Without roles, 'balanced' is the data's typical play; only the chase shifts it."""
        inn = match.inn
        if inn.target is not None and inn.balls_left:
            rrr = inn.need / (inn.balls_left / 6)
            par = par_rate(match)
            if rrr > par + 3.0 and inn.wickets < 8:
                return "hit_out"
            if rrr > par + 1.2:
                return "attack"
            if rrr < par - 2.5 and inn.wickets >= 5:
                return "block"
        elif inn.wickets >= 7 and inn.balls_left > 30:
            return "block"
        return "balanced"

    def batting(self, match):
        inn = match.inn
        return {b: self.neutral(match) for b in (inn.striker, inn.non_striker) if b}

    def new_batter(self, match):
        for name in self.batting_order:
            if name in match.inn.yet_to_bat:
                return name, self.neutral(match)
        return match.inn.yet_to_bat[0], "balanced"


def win_probability(match, team, n=200, captains=None, seed=0):
    """Share of rollouts `team` wins from here (a tie counts half)."""
    if match.result:
        return 1.0 if match.winner == team else (0.5 if match.winner == "tie" else 0.0)
    captains = captains or {t: DefaultCaptain() for t in match.teams}
    total = 0.0
    for i in range(n):
        c = match.clone(seed * 100003 + i)
        c.play(captains)
        total += 1.0 if c.winner == team else (0.5 if c.winner == "tie" else 0.0)
    return total / n
