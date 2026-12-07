"""T20 match engine: rules, decision points and built-in captains.

Decisions (who makes them):
  bowling     the fielding captain, at the start of every over: bowler + field
  batting     the batting captain, at the start of every over: intent
  new_batter  the batting captain, after each wicket: who comes in

Drive a match with `play(captains, stop_for=...)`, or call `decision()`,
`decide(...)` and `step()` yourself (the web UI does this for a human side).
"""

import copy
import math
import random
from dataclasses import dataclass, field
from typing import Optional

from cricket_captain.ballmodel import FIELDS, INTENTS, phase_of

RUN_VALUES = {"0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "6": 6}


@dataclass
class Team:
    name: str
    short: str
    players: list            # batting order
    bowlers: list            # designated bowling options
    keeper: Optional[str] = None


@dataclass
class BatterCard:
    name: str
    position: int
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    dismissal: Optional[str] = None   # None while not out


@dataclass
class BowlerCard:
    name: str
    balls: int = 0          # legal balls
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
    ball: int                # legal balls in the over after this delivery
    bowler: str
    batter: str
    outcome: str             # 0 1 2 3 4 6 W wd nb bye
    runs: int                # total runs added
    score: int
    wickets: int
    text: str
    player_out: Optional[str] = None
    free_hit: bool = False


class Innings:
    def __init__(self, number, batting, bowling, overs, target=None):
        self.number, self.batting, self.bowling = number, batting, bowling
        self.overs, self.target = overs, target
        self.quota = math.ceil(overs / 5)
        self.runs = self.wickets = self.legal = self.extras = 0
        self.cards = {}
        self.bowl_cards = {}
        self.yet_to_bat = list(batting.players)
        self.striker = self._bring_in(self.yet_to_bat.pop(0))
        self.non_striker = self._bring_in(self.yet_to_bat.pop(0))
        self.bowler = None
        self.last_bowler = None
        self.field = "balanced"
        self.intent = "normal"
        self.free_hit = False
        self.over_conceded = 0
        self.over_wickets = 0
        self.overs_log = []      # one dict per completed over
        self.fow = []            # fall of wickets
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

    def overs_bowled(self, name):
        card = self.bowl_cards.get(name)
        return card.balls // 6 if card else 0

    def bowler_status(self, name):
        """None if `name` may bowl the next over, else the reason they may not."""
        if name not in self.bowling.players:
            return "not in the XI"
        if name == self.last_bowler:
            return "bowled the last over"
        if self.overs_bowled(name) >= self.quota:
            return f"has bowled the maximum {self.quota} overs"
        return None

    def legal_bowlers(self):
        options = [b for b in self.bowling.bowlers if self.bowler_status(b) is None]
        if not options:   # planning ran out of specialists: part-timers may bowl
            options = [p for p in self.bowling.players if self.bowler_status(p) is None]
        return options

    def summary(self):
        return f"{self.batting.short} {self.runs}/{self.wickets} ({self.overs_str} ov)"


class Match:
    def __init__(self, model, batting_first, fielding_first, overs=20, overs_second=None,
                 target=None, seed=None, title="", venue=""):
        self.model = model
        self.teams = {batting_first.short: batting_first, fielding_first.short: fielding_first}
        self.overs_second = overs_second or overs
        self.target_override = target
        self.title, self.venue = title, venue
        self.rng = random.Random(seed)
        self.innings = [Innings(1, batting_first, fielding_first, overs)]
        self.pending = []
        self.events = []
        self.record = True
        self.result = None
        self.winner = None       # team short name, or "tie"
        self._start_over()

    @property
    def inn(self):
        return self.innings[-1]

    # ---------- decisions ----------

    def _start_over(self):
        inn = self.inn
        self.pending += [("bowling", inn.bowling.short), ("batting", inn.batting.short)]

    def decision(self):
        """(kind, team short) of the next decision needed, or None."""
        return self.pending[0] if self.pending else None

    def options(self):
        kind_team = self.decision()
        if not kind_team:
            return None
        kind, team = kind_team
        inn = self.inn
        if kind == "bowling":
            return {"bowlers": inn.legal_bowlers(), "fields": list(FIELDS)}
        if kind == "batting":
            return {"intents": list(INTENTS)}
        return {"batters": list(inn.yet_to_bat)}

    def decide(self, kind, bowler=None, field=None, intent=None, batter=None):
        if not self.pending or self.pending[0][0] != kind:
            raise ValueError(f"no {kind} decision is pending (pending: {self.decision()})")
        inn = self.inn
        if kind == "bowling":
            status = inn.bowler_status(bowler) if bowler else "no bowler given"
            if status:
                raise ValueError(f"{bowler} cannot bowl: {status}")
            if bowler not in inn.legal_bowlers():
                raise ValueError(f"{bowler} is not a bowling option while specialists remain")
            field = field or "balanced"
            if field not in FIELDS:
                raise ValueError(f"field must be one of {FIELDS}")
            inn.bowler, inn.field = bowler, field
            inn.bowl_cards.setdefault(bowler, BowlerCard(bowler))
            inn.over_conceded = inn.over_wickets = 0
        elif kind == "batting":
            if intent not in INTENTS:
                raise ValueError(f"intent must be one of {INTENTS}")
            inn.intent = intent
        elif kind == "new_batter":
            if batter not in inn.yet_to_bat:
                raise ValueError(f"{batter} is not waiting to bat")
            inn.yet_to_bat.remove(batter)
            name = inn._bring_in(batter)
            if inn.striker is None:
                inn.striker = name
            else:
                inn.non_striker = name
        self.pending.pop(0)

    # ---------- one delivery ----------

    def step(self):
        if self.result:
            raise ValueError("match is over")
        if self.pending:
            raise ValueError(f"decision pending: {self.decision()}")
        inn, m, rng = self.inn, self.model, self.rng
        phase = phase_of(inn.over_number, inn.overs)
        bowler = inn.bowl_cards[inn.bowler]
        bat = inn.cards[inn.striker]
        over, free_hit = inn.over_number, inn.free_hit
        p_wide, p_nb = m.extras_probs(inn.bowler, phase)
        x = rng.random()

        if x < p_wide:
            inn.runs += 1
            inn.extras += 1
            bowler.runs += 1
            bowler.wides += 1
            inn.over_conceded += 1
            self._log(inn, over, bat.name, "wd", 1, "wide")
            return self._check_end(inn)

        if x < p_wide + p_nb:
            out = m.sample_legal(rng, bat.name, inn.bowler, inn.number - 1, phase, bat.position,
                                 bat.balls, inn.intent, inn.field, True)
            r = RUN_VALUES.get(out, 0)
            self._bat_runs(bat, r)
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

        out = m.sample_legal(rng, bat.name, inn.bowler, inn.number - 1, phase, bat.position,
                             bat.balls, inn.intent, inn.field, free_hit)
        inn.free_hit = False
        inn.legal += 1
        bowler.balls += 1
        bat.balls += 1
        if out == "W":
            kind = "run out" if free_hit else m.sample_wicket_kind(rng)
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
            self._log(inn, over, bat.name, "W", 0, f"OUT! {victim} {text}", player_out=victim,
                      free_hit=free_hit)
            if inn.wickets < 10 and inn.yet_to_bat and not self._innings_complete(inn):
                self.pending.insert(0, ("new_batter", inn.batting.short))
        elif out == "bye":
            inn.runs += 1
            inn.extras += 1
            bowler.dots += 1
            self._log(inn, over, bat.name, "bye", 1, "leg bye, 1 run", free_hit=free_hit)
            inn.striker, inn.non_striker = inn.non_striker, inn.striker
        else:
            r = RUN_VALUES[out]
            self._bat_runs(bat, r)
            inn.runs += r
            bowler.runs += r
            inn.over_conceded += r
            if r == 0:
                bowler.dots += 1
            words = {0: "no run", 1: "1 run", 2: "2 runs", 3: "3 runs", 4: "FOUR", 6: "SIX"}[r]
            self._log(inn, over, bat.name, out, r, words, free_hit=free_hit)
            if r % 2:
                inn.striker, inn.non_striker = inn.non_striker, inn.striker

        if inn.legal % 6 == 0:
            if inn.over_conceded == 0:
                bowler.maidens += 1
            inn.overs_log.append({"over": over + 1, "bowler": inn.bowler, "runs": inn.over_conceded,
                                  "wickets": inn.over_wickets, "score": inn.runs,
                                  "total_wickets": inn.wickets})
            inn.striker, inn.non_striker = inn.non_striker, inn.striker
            inn.last_bowler, inn.bowler = inn.bowler, None
        return self._check_end(inn)

    def _bat_runs(self, card, r):
        card.runs += r
        card.fours += r == 4
        card.sixes += r == 6

    def _dismissal(self, kind, inn):
        bowler = inn.bowler
        fielders = [p for p in inn.bowling.players if p != bowler]
        keeper = inn.bowling.keeper or "the keeper"
        if kind == "caught":
            return f"c {self.rng.choice(fielders)} b {bowler}"
        if kind == "caught and bowled":
            return f"c & b {bowler}"
        if kind == "stumped":
            return f"st {keeper} b {bowler}"
        if kind == "run out":
            return f"run out ({self.rng.choice(fielders)})"
        if kind == "lbw":
            return f"lbw b {bowler}"
        if kind == "hit wicket":
            return f"hit wicket b {bowler}"
        return f"b {bowler}"

    def _log(self, inn, over, batter, outcome, runs, words, player_out=None, free_hit=False):
        if not self.record:
            return
        if outcome in ("wd", "nb"):
            ball = inn.legal % 6            # extras: legal balls so far in the over
        else:
            ball = (inn.legal - 1) % 6 + 1  # this legal ball's number in the over
        self.events.append(Delivery(
            inn.number, over, ball, inn.bowler, batter, outcome, runs, inn.runs, inn.wickets,
            f"{over}.{ball} {inn.bowler} to {batter}: {words}", player_out, free_hit))

    def _innings_complete(self, inn):
        return (inn.legal >= inn.overs * 6 or inn.wickets >= 10
                or (inn.target is not None and inn.runs >= inn.target)
                or (inn.striker is None and not inn.yet_to_bat)
                or (inn.non_striker is None and not inn.yet_to_bat))

    def _check_end(self, inn):
        if not self._innings_complete(inn):
            if inn.bowler is None and not any(k == "bowling" for k, _ in self.pending):
                self._start_over()
            return
        inn.done = True
        if inn.bowler is not None and inn.legal % 6:   # innings ended mid-over
            inn.overs_log.append({"over": inn.over_number + 1, "bowler": inn.bowler,
                                  "runs": inn.over_conceded, "wickets": inn.over_wickets,
                                  "score": inn.runs, "total_wickets": inn.wickets})
        self.pending = []
        if inn.number == 1:
            target = self.target_override or inn.runs + 1
            self.innings.append(Innings(2, inn.bowling, inn.batting, self.overs_second, target))
            self._start_over()
            return
        if inn.runs >= inn.target:
            self.winner = inn.batting.short
            left = inn.balls_left
            self.result = (f"{inn.batting.short} won by {10 - inn.wickets} wickets"
                           + (f" ({left} balls left)" if left else ""))
        elif inn.runs == inn.target - 1:
            self.winner, self.result = "tie", "Match tied"
        else:
            self.winner = inn.bowling.short
            self.result = f"{inn.bowling.short} won by {inn.target - 1 - inn.runs} runs"

    # ---------- driving ----------

    def play(self, captains, stop_for=(), stop_at_over_end=False):
        """Resolve decisions with `captains` (team short -> Captain) and bowl balls until
        a team in `stop_for` must decide, the match ends, or (optionally) an over ends."""
        start = (len(self.innings), self.inn.legal)
        while not self.result:
            d = self.decision()
            if d:
                kind, team = d
                if team in stop_for:
                    return d
                if stop_at_over_end and (len(self.innings), self.inn.legal) != start \
                        and kind == "bowling":
                    return d
                captains[team].decide(self, kind)
                continue
            self.step()
        return None

    def clone(self, seed=None):
        """Independent copy for rollouts (no event log)."""
        c = copy.copy(self)
        memo = {id(t): t for t in self.teams.values()}
        memo[id(self.model)] = self.model
        c.innings = copy.deepcopy(self.innings, memo)
        c.pending = list(self.pending)
        c.events = []
        c.record = False
        c.rng = random.Random(seed)
        return c


# ---------- captains ----------

class Captain:
    def decide(self, match, kind):
        if kind == "bowling":
            bowler, field = self.bowling(match)
            match.decide("bowling", bowler=bowler, field=field)
        elif kind == "batting":
            match.decide("batting", intent=self.batting(match))
        else:
            match.decide("new_batter", batter=self.new_batter(match))

    def bowling(self, match):
        raise NotImplementedError

    def batting(self, match):
        raise NotImplementedError

    def new_batter(self, match):
        return match.inn.yet_to_bat[0]


WICKET_RUNS = 8.0    # rough value of a wicket in runs, for the default captain's bowler choice


class DefaultCaptain(Captain):
    """A sensible, rule-based IPL captain. The opponent and the rollout policy."""

    def bowler_cost(self, match, name):
        inn, m = match.inn, match.model
        phase = phase_of(inn.over_number, inn.overs)
        cost = 0.0
        for b in (inn.striker, inn.non_striker):
            if b is None:
                continue
            card = inn.cards[b]
            rpb, w = m.expected(b, name, inn.number - 1, phase, card.position, card.balls)
            cost += 3 * rpb - 3 * w * WICKET_RUNS
        return cost

    def bowling(self, match):
        inn, m = match.inn, match.model
        options = inn.legal_bowlers()
        phase = phase_of(inn.over_number, inn.overs)
        overs_after = inn.overs - inn.over_number - 1

        def death_cost(name):
            rpb, w = m.expected("", name, inn.number - 1, 2, 5, 15)
            return 6 * rpb - 6 * w * WICKET_RUNS

        death_best = sorted(inn.bowling.bowlers, key=death_cost)[:2]

        def capacity_after(name):
            return sum(inn.quota - inn.overs_bowled(b) - (b == name) for b in inn.bowling.bowlers)

        def score(name):
            s = self.bowler_cost(match, name)
            left = inn.quota - inn.overs_bowled(name)
            if phase < 2 and name in death_best and left <= 2:
                s += 4.0            # save the death bowlers
            if capacity_after(name) < overs_after:
                s += 50.0           # would leave overs nobody can bowl
            return s

        bowler = min(options, key=score)
        field = ("attacking", "balanced", "defensive")[phase]
        if inn.target is not None and inn.need is not None and inn.balls_left:
            rrr = 6 * inn.need / inn.balls_left
            if rrr > 12:
                field = "attacking"
            elif rrr < 7:
                field = "defensive"
        return bowler, field

    def batting(self, match):
        """Normal means "what a typical IPL side does here", so deviate only when
        the chase is far from par or the innings is collapsing."""
        inn = match.inn
        wickets_left = 10 - inn.wickets
        overs_left = inn.balls_left / 6
        if inn.target is not None and inn.balls_left:
            rrr = inn.need / overs_left
            par = par_rate(match)
            if rrr > par + 3.0 and wickets_left > 2:
                return "all_out"
            if rrr > par + 1.2:
                return "attack"
            if rrr < par - 2.5 and wickets_left <= 5:
                return "defend"
            return "normal"
        if wickets_left <= 3 and overs_left > 5:
            return "defend"
        return "normal"


def par_rate(match):
    """Runs per over a typical side scores over the remaining overs at normal intent."""
    inn, m = match.inn, match.model
    if not inn.balls_left:
        return 0.0
    total = 0.0
    for ball in range(inn.legal, inn.overs * 6):
        p = m.league[inn.number - 1][phase_of(ball // 6, inn.overs)]
        total += p[1] + 2 * p[2] + 3 * p[3] + 4 * p[4] + 6 * p[5] + p[7]
    return 6 * total / inn.balls_left


class ScriptedCaptain(DefaultCaptain):
    """Repeats a real match's bowling changes and batting order; falls back to
    the default captain when the script is impossible in the simulated state."""

    def __init__(self, bowling_plan, batting_order, intent=None, field="balanced"):
        self.bowling_plan = bowling_plan
        self.batting_order = batting_order
        self.intent, self.field = intent, field
        self.deviations = 0

    def bowling(self, match):
        inn = match.inn
        name = self.bowling_plan.get(inn.over_number)
        if name and name in inn.legal_bowlers():
            return name, self.field
        self.deviations += 1
        return super().bowling(match)

    def batting(self, match):
        """Intent is not in the data: a fixed intent if given, else the default rule."""
        return self.intent or super().batting(match)

    def new_batter(self, match):
        for name in self.batting_order:
            if name in match.inn.yet_to_bat:
                return name
        return super().new_batter(match)


def win_probability(match, team, n=200, captains=None, seed=0):
    """Share of rollouts `team` wins from the current state (a tie counts half),
    with default captains for both sides unless `captains` is given."""
    if match.result:
        return 1.0 if match.winner == team else (0.5 if match.winner == "tie" else 0.0)
    captains = captains or {t: DefaultCaptain() for t in match.teams}
    total = 0.0
    for i in range(n):
        c = match.clone(seed * 100003 + i)
        c.play(captains)
        total += 1.0 if c.winner == team else (0.5 if c.winner == "tie" else 0.0)
    return total / n
