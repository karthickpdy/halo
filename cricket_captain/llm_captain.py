"""A captain played by a language model, or by any text policy.

The model makes the same decisions as the person in the web game, from the same information:

    xi          the XI in batting order, before each match (conditions and both squads known)
    toss        bat or bowl, when the toss is won
    bowling     the bowler, plan and field at the start of each over
    batting     each batter's aggression for the over (the bowler is known by then)
    new_batter  who goes in after a wicket, and how they start

Each decision is a chat prompt; the reply must contain one JSON object. Replies are parsed
leniently (code fences, text around the JSON, names written as "Bumrah" or "Jasprit Bumrah")
and validated against the rules. An unusable reply is replaced by the AI captain's choice and
counted, since the invalid-reply rate is itself something training should bring down. Every
decision is logged (prompt, reply, action, fallback) for evaluation and as training data.

A policy is any callable `policy(messages, ctx) -> str`. Model policies ignore `ctx`; the
rules and random policies use it, so the whole text pipeline can be tested without a model.

    python3 -m cricket_captain.llm_captain --policy rules --cups 50
    python3 -m cricket_captain.llm_captain --policy chat --model openai/gpt-oss-20b --cups 2 --confirm-spend
"""

import argparse
import json
import math
import os
import pathlib
import random
import time
import urllib.error
import urllib.request
from collections import Counter

from cricket_captain import mechanics as mx
from cricket_captain.cricsheet import _ssl_context
from cricket_captain import squads
from cricket_captain.engine import Captain, DefaultCaptain

HAND = {"R": "right-handed", "L": "left-handed"}


def style_text(style):
    return squads.STYLE_TEXT[style].lower() if style else "not a regular bowler"
PHASE = ("powerplay", "middle overs", "death overs")

SYSTEM = (
    "You are the captain of {team} in a T20 international. You make the captain's calls: the XI, "
    "the toss, who bowls each over with what plan and field, how aggressively each batter plays, "
    "and who goes in after a wicket. Your goal is to win the match. The projections you are shown "
    "come from a model of these players and are honest averages; luck decides individual balls. "
    "Reply with one JSON object in the format asked for, and nothing else after it."
)


# ---------- names ----------

class Names:
    """Resolves the many ways a player can be written to their Cricsheet name."""

    def __init__(self, players):
        self.full = {}
        keys = {}
        for p in players:
            for k in {p.name, p.full, p.short, p.full.split()[-1]}:
                keys.setdefault(k.lower(), set()).add(p.name)
            self.full[p.name] = p.full
        self.lookup = {k: next(iter(v)) for k, v in keys.items() if len(v) == 1}

    def resolve(self, text):
        if not isinstance(text, str):
            return None
        return self.lookup.get(" ".join(text.replace("_", " ").split()).lower())


def squad_of(team):
    """Team in a match -> its Squad-like player attributes."""
    return [team.attrs[n] for n in team.players]


# ---------- parsing ----------

def extract_json(text):
    """The first JSON object in a reply (fences and surrounding text allowed)."""
    if not isinstance(text, str):
        raise ValueError("no reply")
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        pass
                    break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in the reply")


def norm_option(value, allowed):
    if not isinstance(value, str):
        return None
    v = value.strip().lower().replace(" ", "_").replace("-", "_")
    v = {"hitout": "hit_out", "wide_line": "wide", "attack_stumps": "stumps"}.get(v, v)
    return v if v in allowed else None


# ---------- rendering the match ----------

def fmt_overs(legal):
    return f"{legal // 6}.{legal % 6}"


def player_line(model, p):
    c = model.card(p.name)
    bits = [HAND[p.bat]]
    if p.bowl:
        bits.append(style_text(p.bowl))
    if p.keeper:
        bits.append("wicketkeeper")
    stats = []
    if c.get("bat_sr") and c["balls_batted"] >= 60:
        stats.append(f"bats at strike rate {c['bat_sr']:.0f}, out every {c['bat_balls_per_out']:.0f} balls")
    if c.get("bowl_econ") and c["balls_bowled"] >= 60:
        stats.append(f"bowls at {c['bowl_econ']:.1f} an over, a wicket every {c['bowl_balls_per_wkt']:.0f} balls")
    if not stats:
        stats.append("little recent data (treat as an average international player)")
    role = f"{p.role}" + (f", best bowling in the {'/'.join(p.bowl_roles)}" if p.bowl_roles else "")
    return f"- {p.full} ({', '.join(bits)}; {role}): {'; '.join(stats)}"


def conditions_lines(cond, stage):
    return [f"{stage}." if stage else "",
            f"Ground: {cond.venue}. {cond.note}".strip(),
            f"Pitch: {cond.pitch}. {squads.PITCHES[cond.pitch]}.",
            f"Dew: {squads.DEW[cond.dew]}."]


def situation(match, team):
    """Score, chase and the last over, from `team`'s point of view."""
    inn = match.inn
    us_batting = inn.batting.short == team
    side = "You are batting" if us_batting else f"{inn.batting.name} are batting"
    lines = [f"{match.title} at {match.venue}. Pitch: {match.pitch}. Dew: {match.dew}.",
             f"{side}: {inn.runs}/{inn.wickets} after {fmt_overs(inn.legal)} of {inn.overs} overs"
             + (f" (run rate {6 * inn.runs / inn.legal:.2f})." if inn.legal else ".")]
    if inn.target is not None:
        rrr = 6 * inn.need / inn.balls_left if inn.balls_left else 0
        lines.append(f"Target {inn.target}: {inn.need} needed from {inn.balls_left} balls (required rate {rrr:.2f}).")
    else:
        first = match.innings[0]
        lines.append("First innings." if inn.number == 1 else f"First innings: {first.runs}/{first.wickets}.")
    if inn.overs_log:
        last = inn.overs_log[-1]
        lines.append(f"Last over: {inn.bowling.display(last['bowler'])}, {last['runs']} runs, {last['wickets']} wicket(s).")
    return lines


def batter_now(match, name):
    inn = match.inn
    c = inn.cards.get(name)
    team = inn.batting
    on = " (on strike)" if name == inn.striker else ""
    if not c:
        return team.attrs[name].full
    role = team.roles.get(name, team.attrs[name].role)
    state = "tail" if role == "tail" else ("new" if c.balls < 6 else ("set" if c.balls >= 15 else "settling"))
    bat_form = match.form.get(name, (None, None))[0]
    cue = f", {mx.form_label(bat_form, c.balls)}" if c.balls >= 6 and bat_form is not None else ""
    return f"{team.attrs[name].full}, {HAND[team.hand(name)]}: {c.runs} off {c.balls} [{state}{cue}]{on}"


def prompt_bowling(match, team):
    inn = match.inn
    options = inn.legal_bowlers()
    aggr = {b: inn.aggression.get(b, "balanced") for b in (inn.striker, inn.non_striker) if b}
    lines = situation(match, team)
    lines.append("At the crease: " + "; ".join(batter_now(match, b) for b in (inn.striker, inn.non_striker) if b) + ".")
    lines.append(f"\nYou are choosing the bowler for over {inn.over_number + 1} of {inn.overs} "
                 f"({PHASE[inn.phase]}). A bowler may bowl {inn.quota} overs and never two in a row.")
    if inn.phase == 0:
        lines.append("Powerplay field rule: only 2 fielders allowed outside the circle (defensive fields cannot protect boundaries).")
    if inn.last_plan and inn.last_plan != "mix":
        lines.append(f"Previous over plan: {inn.last_plan} (repeating the same non-mix plan vs a set batter loses edge).")
    lines.append("Bowlers you can choose (projection: runs in the over and the chance of at least one wicket, "
                 "with a mixed plan and balanced field against these batters; then the same projection for each "
                 "plan and each field, as runs/wicket chance):")
    for b in options:
        p = inn.bowling.attrs[b]
        card = inn.bowl_cards.get(b)
        bowl_form = match.form.get(b, (None, None))[1]
        form_cue = f", {mx.form_label(bowl_form, card.balls)}" if card and card.balls >= 6 and bowl_form is not None else ""
        so_far = f"{inn.overs_bowled(b)} over(s) bowled for {card.runs} runs and {card.wickets} wicket(s){form_cue}" if card and card.balls \
            else "not bowled yet"
        runs, wk = match.expected_over(b, aggr, "mix", "balanced", [x for x in (inn.striker, inn.non_striker) if x])
        matchups = ", ".join(f"{inn.batting.attrs[x].short}: {mx.matchup_text(p.bowl, inn.batting.hand(x))}"
                             for x in (inn.striker, inn.non_striker) if x)
        best = f"; best in the {'/'.join(inn.bowling.bowl_roles.get(b, ()))}" if inn.bowling.bowl_roles.get(b) else ""
        lines.append(f"- {p.full} ({style_text(p.bowl)}): {so_far}; about {runs} runs, "
                     f"wicket chance {wk:.0%}; matchups {matchups}{best}")
        crease = [x for x in (inn.striker, inn.non_striker) if x]
        plans = ", ".join("{} {}/{:.0%}".format(pl, *match.expected_over(b, aggr, pl, "balanced", crease))
                          for pl in mx.PLANS)
        fields = ", ".join("{} {}/{:.0%}".format(f, *match.expected_over(b, aggr, "mix", f, crease))
                           for f in mx.FIELDS)
        lines.append(f"    plans (balanced field): {plans}; fields (mix plan): {fields}")
    unavailable = [f"{inn.bowling.attrs[b].full} ({inn.bowler_status(b)})" for b in inn.bowling.bowlers
                   if b not in options and inn.bowler_status(b)]
    if unavailable:
        lines.append("Not available: " + "; ".join(unavailable) + ".")
    left = inn.overs - inn.over_number - 1
    spare = sum(inn.quota - inn.overs_bowled(b) for b in inn.bowling.bowlers)
    lines.append(f"After this over, {left} overs remain and your bowlers have {spare - 1} overs left between them.")
    lines.append("Plans: " + "; ".join(f"{k} ({v})" for k, v in mx.PLAN_TEXT.items()) + ".")
    lines.append("Fields: " + "; ".join(f"{k} ({v})" for k, v in mx.FIELD_TEXT.items()) + ".")
    lines.append('\nReply with JSON: {"bowler": "<name>", "plan": "stumps|wide|short|mix", '
                 '"field": "attacking|balanced|defensive"}')
    return "\n".join(lines), options


def prompt_batting(match, team):
    inn = match.inn
    crease = [b for b in (inn.striker, inn.non_striker) if b]
    bowler = inn.bowler
    style = inn.bowling.style(bowler)
    lines = situation(match, team)
    bcard = inn.bowl_cards.get(bowler)
    bowl_form = match.form.get(bowler, (None, None))[1]
    form_cue = f", {mx.form_label(bowl_form, bcard.balls)}" if bcard and bcard.balls >= 6 and bowl_form is not None else ""
    lines.append(f"\nOver {inn.over_number + 1} ({PHASE[inn.phase]}) is bowled by {inn.bowling.attrs[bowler].full} "
                 f"({style_text(style)}{form_cue}), bowling a {inn.plan} plan with a {inn.field} field. "
                 f"Wickets in hand: {10 - inn.wickets}.")
    waiting = [inn.batting.attrs[n] for n in inn.yet_to_bat]
    if waiting:
        lines.append("Still to bat: " + ", ".join(f"{p.full} ({p.role})" for p in waiting) + ".")
    lines.append("Set each batter's aggression for this over. Projection if that batter faced the whole over "
                 "(runs, and the chance they are out):")
    for b in crease:
        proj = []
        for level in mx.AGGRESSION:
            runs, wk = match.expected_over(bowler, level, None, None, [b])
            proj.append(f"{level} {runs} runs/{wk:.0%}")
        lines.append(f"- {batter_now(match, b)}; matchup {mx.matchup_text(style, inn.batting.hand(b))}; "
                     f"now {inn.aggression.get(b, 'balanced')}. " + ", ".join(proj))
    lines.append("Levels: " + "; ".join(f"{k} ({v})" for k, v in mx.AGGRESSION_TEXT.items()) + ".")
    names = ", ".join(f'"{inn.batting.attrs[b].full}": "<level>"' for b in crease)
    lines.append('\nReply with JSON: {"aggression": {' + names + '}}  (levels: block, rotate, balanced, attack, hit_out)')
    return "\n".join(lines), crease


def prompt_new_batter(match, team):
    inn = match.inn
    last = next((e for e in reversed(match.events) if e.player_out), None)
    lines = situation(match, team)
    if last:
        lines.append(f"Wicket: {last.text.split(': ', 1)[-1]}")
    partner = inn.striker or inn.non_striker
    if partner:
        lines.append(f"Partner at the crease: {batter_now(match, partner)}.")
    bowler = inn.bowler or inn.last_bowler
    style = inn.bowling.style(bowler) if bowler else None
    left = 6 - inn.legal % 6 if inn.bowler else 0
    if bowler and inn.bowler:
        lines.append(f"{inn.bowling.attrs[bowler].full} ({style_text(style)}) has {left} ball(s) "
                     f"left in this over.")
    lines.append(f"\nChoose who goes in next and how they start. Wickets in hand after this: {10 - inn.wickets - 1}.")
    lines.append("Waiting to bat (your planned order first):")
    for n in inn.yet_to_bat:
        p = inn.batting.attrs[n]
        c = match.model.card(n)
        stat = (f"strike rate {c['bat_sr']:.0f}, out every {c['bat_balls_per_out']:.0f} balls"
                if c.get("bat_sr") and c["balls_batted"] >= 60 else "little batting data")
        mu = f"; v the current bowler: {mx.matchup_text(style, p.bat)}" if style and inn.bowler else ""
        lines.append(f"- {p.full} ({HAND[p.bat]}, {inn.batting.roles.get(n, p.role)}): {stat}{mu}")
    lines.append("Levels: " + "; ".join(f"{k} ({v})" for k, v in mx.AGGRESSION_TEXT.items()) + ".")
    lines.append('\nReply with JSON: {"batter": "<name>", "aggression": "block|rotate|balanced|attack|hit_out"}')
    return "\n".join(lines), list(inn.yet_to_bat)


def prompt_xi(model, squad, opponent, cond, stage):
    lines = [x for x in conditions_lines(cond, stage) if x]
    lines.append(f"\nYour squad ({squad.country}), stats from recent T20 internationals and IPL matches:")
    lines += [player_line(model, p) for p in squad.players]
    lines.append(f"\nTheir squad ({opponent.country}); they pick their 11 in secret:")
    lines += [player_line(model, p) for p in opponent.players]
    lines.append("\nPick your XI in batting order. Rules: exactly 11 players from your squad, at least one "
                 "wicketkeeper, and at least 5 players who bowl (20 overs, at most 4 each).")
    lines.append('\nReply with JSON: {"xi": ["<name>", ... 11 names in batting order]}')
    return "\n".join(lines)


def prompt_toss(cond, stage, team, opponent):
    lines = [x for x in conditions_lines(cond, stage) if x]
    lines.append(f"\nYou ({team}) won the toss against {opponent}. Bat first or bowl first?")
    lines.append('\nReply with JSON: {"choice": "bat|bowl"}')
    return "\n".join(lines)


def messages_for(team_name, user):
    return [{"role": "system", "content": SYSTEM.format(team=team_name)}, {"role": "user", "content": user}]


# ---------- the captain ----------

def take_call_meta(policy):
    """The API call's id, provider, token usage and finish reason, if the policy exposes them."""
    meta = getattr(policy, "last", None)
    if meta is not None:
        policy.last = None
    return meta


def clear_call_meta(policy):
    if hasattr(policy, "last"):
        policy.last = None


class ReplayMismatch(Exception):
    """A replay asked for a different decision (or saw a different prompt) than the trace holds."""


class ModelCaptain(Captain):
    """Answers in-match decisions with a text policy, falling back to the AI captain."""

    def __init__(self, team, policy, trace=None):
        self.team = team
        self.policy = policy
        self.trace = trace if trace is not None else []
        self.fallback = DefaultCaptain()

    def _ask(self, match, kind, user, ctx):
        msgs = messages_for(match.teams[self.team].name, user)
        t0 = time.time()
        clear_call_meta(self.policy)
        try:
            reply = self.policy(msgs, ctx)
        except ReplayMismatch:
            raise
        except Exception as e:      # a failed call is a missing reply, recorded like a bad one
            reply, ctx["call_error"] = None, f"{type(e).__name__}: {e}"
        inn = match.inn
        rec = {"kind": kind, "team": self.team, "innings": inn.number, "over": inn.over_number,
               "ball": inn.legal, "batting": inn.batting.short, "score": [inn.runs, inn.wickets],
               "target": inn.target, "messages": msgs, "reply": reply, "seconds": round(time.time() - t0, 2)}
        meta = take_call_meta(self.policy)
        if meta:
            rec["call"] = meta
        if ctx.get("call_error"):
            rec["call_error"] = ctx["call_error"]
        self.trace.append(rec)
        return reply, rec

    def decide(self, match, kind):
        inn = match.inn
        names = Names(squad_of(inn.batting if kind != "bowling" else inn.bowling))
        if kind == "bowling":
            user, options = prompt_bowling(match, self.team)
        elif kind == "batting":
            user, options = prompt_batting(match, self.team)
        else:
            user, options = prompt_new_batter(match, self.team)
        reply, rec = self._ask(match, kind, user, {"kind": kind, "match": match, "team": self.team,
                                                   "options": options, "names": names})
        try:
            obj = extract_json(reply)
            if kind == "bowling":
                bowler = names.resolve(obj.get("bowler"))
                if bowler not in options:
                    raise ValueError(f"bowler {obj.get('bowler')!r} is not one of the options")
                plan = norm_option(obj.get("plan", "mix"), mx.PLANS)
                field = norm_option(obj.get("field", "balanced"), mx.FIELDS)
                if plan is None or field is None:
                    raise ValueError(f"bad plan or field: {obj.get('plan')!r}, {obj.get('field')!r}")
                action = {"bowler": bowler, "plan": plan, "field": field}
                match.decide("bowling", bowler=bowler, plan=plan, field=field)
            elif kind == "batting":
                raw = obj.get("aggression")
                if not isinstance(raw, dict):
                    raise ValueError("aggression must be an object of batter: level")
                levels = {}
                for k, v in raw.items():
                    who, level = names.resolve(k), norm_option(v, mx.AGGRESSION)
                    if who in options and level:
                        levels[who] = level
                missing = [b for b in options if b not in levels]
                if missing:
                    raise ValueError(f"no valid level for {', '.join(missing)}")
                action = {"aggression": levels}
                match.decide("batting", aggression=levels)
            else:
                batter = names.resolve(obj.get("batter"))
                level = norm_option(obj.get("aggression", "balanced"), mx.AGGRESSION)
                if batter not in options:
                    raise ValueError(f"batter {obj.get('batter')!r} is not waiting to bat")
                if level is None:
                    raise ValueError(f"bad aggression {obj.get('aggression')!r}")
                action = {"batter": batter, "aggression": level}
                match.decide("new_batter", batter=batter, aggression=level)
            rec.update(valid=True, action=action)
        except ValueError as e:
            rec.update(valid=False, error=str(e))
            self.fallback.decide(match, kind)
            rec["fallback"] = True


def model_pick_xi(policy, trace):
    """For play_cup: the model picks India's XI for a fixture (AI pick if the reply is unusable)."""
    from cricket_captain.game import ai_pick_xi

    def pick(cup, fx):
        squad = cup.squads[cup.human]
        a, b = cup.teams(fx)
        opp = cup.squads[b if a == cup.human else a]
        cond = cup.conditions(fx)
        user = prompt_xi(cup.model, squad, opp, cond, f"T20 World Cup 2024, {fx.stage}, {fx.date}: "
                                                      f"{squad.country} v {opp.country}")
        msgs = messages_for(squad.country, user)
        names = Names(squad.players)
        ctx = {"kind": "xi", "cup": cup, "fixture": fx, "squad": squad, "names": names}
        rec = {"kind": "xi", "team": cup.human, "fixture": fx.id, "messages": msgs}
        t0 = time.time()
        clear_call_meta(policy)
        try:
            reply = policy(msgs, ctx)
        except ReplayMismatch:
            raise
        except Exception as e:
            reply, rec["call_error"] = None, f"{type(e).__name__}: {e}"
        rec.update(reply=reply, seconds=round(time.time() - t0, 2))
        meta = take_call_meta(policy)
        if meta:
            rec["call"] = meta
        trace.append(rec)
        try:
            raw = extract_json(reply).get("xi")
            if not isinstance(raw, list):
                raise ValueError("xi must be a list of 11 names")
            xi = [names.resolve(x) for x in raw]
            if None in xi:
                raise ValueError(f"unknown player {raw[xi.index(None)]!r}")
            problems = squads.validate_xi(squad, xi)
            if problems:
                raise ValueError("; ".join(problems))
            rec.update(valid=True, action={"xi": xi})
            return xi
        except ValueError as e:
            rec.update(valid=False, error=str(e), fallback=True)
            return ai_pick_xi(squad, cup.model, cond.pitch)
    return pick


def model_toss(policy, trace):
    def choose(cup, fx):
        a, b = cup.teams(fx)
        opp = cup.squads[b if a == cup.human else a]
        cond = cup.conditions(fx)
        msgs = messages_for(cup.squads[cup.human].country,
                            prompt_toss(cond, f"T20 World Cup 2024, {fx.stage}", cup.squads[cup.human].country,
                                        opp.country))
        rec = {"kind": "toss", "team": cup.human, "fixture": fx.id, "messages": msgs}
        clear_call_meta(policy)
        t0 = time.time()
        try:
            reply = policy(msgs, {"kind": "toss", "cup": cup, "fixture": fx})
        except ReplayMismatch:
            raise
        except Exception as e:
            reply, rec["call_error"] = None, f"{type(e).__name__}: {e}"
        rec.update(reply=reply, seconds=round(time.time() - t0, 2))
        meta = take_call_meta(policy)
        if meta:
            rec["call"] = meta
        trace.append(rec)
        try:
            choice = norm_option(extract_json(reply).get("choice"), ("bat", "bowl"))
            if choice is None:
                raise ValueError("choice must be bat or bowl")
            rec.update(valid=True, action={"choice": choice})
            return choice
        except ValueError as e:
            rec.update(valid=False, error=str(e), fallback=True)
            return None
    return choose


# ---------- policies ----------

class RulesPolicy:
    """Answers like the AI captain, written as a model would (full names, JSON in prose).
    Playing through the text pipeline must reproduce the AI captain's results."""
    name = "AI captain through the text interface (RulesPolicy)"

    def __call__(self, messages, ctx):
        from cricket_captain.tournament import toss_choice
        kind, cap = ctx["kind"], DefaultCaptain()
        full = (lambda n: ctx["names"].full[n]) if "names" in ctx else (lambda n: n)
        if kind == "xi":
            cup, fx = ctx["cup"], ctx["fixture"]
            xi = cup.real_xi(fx, cup.human)         # what the AI side does: the real XI
            obj = {"xi": [full(n) for n in xi]}
        elif kind == "toss":
            obj = {"choice": toss_choice(ctx["cup"].conditions(ctx["fixture"]))}
        elif kind == "bowling":
            b, plan, field = cap.bowling(ctx["match"])
            obj = {"bowler": full(b), "plan": plan, "field": field}
        elif kind == "batting":
            obj = {"aggression": {full(b): lv for b, lv in cap.batting(ctx["match"]).items()}}
        else:
            b, lv = cap.new_batter(ctx["match"])
            obj = {"batter": full(b), "aggression": lv}
        return f"Here is my call.\n```json\n{json.dumps(obj)}\n```"


class RandomPolicy:
    """Random legal answers: a floor for any captain."""
    name = "random legal answers (RandomPolicy)"

    def __init__(self, seed=0):
        self.rng = random.Random(seed)

    def __call__(self, messages, ctx):
        r, kind = self.rng, ctx["kind"]
        if kind == "xi":
            from cricket_captain.game import batting_order
            squad, cup = ctx["squad"], ctx["cup"]
            for _ in range(200):
                xi = r.sample([p.name for p in squad.players], 11)
                if not squads.validate_xi(squad, xi):
                    return json.dumps({"xi": batting_order(squad, xi, cup.model)})
            return "{}"
        if kind == "toss":
            return json.dumps({"choice": r.choice(["bat", "bowl"])})
        if kind == "bowling":
            return json.dumps({"bowler": r.choice(ctx["options"]), "plan": r.choice(mx.PLANS),
                               "field": r.choice(mx.FIELDS)})
        if kind == "batting":
            return json.dumps({"aggression": {b: r.choice(mx.AGGRESSION) for b in ctx["options"]}})
        return json.dumps({"batter": r.choice(ctx["options"]), "aggression": r.choice(mx.AGGRESSION)})


class ReplayPolicy:
    """Feeds back the replies recorded in a trace, in order. Matches are fully determined by the
    cup seed (synced dice) and the replies, so a replay rebuilds every match exactly. With
    strict=True every prompt must equal the recorded one, which proves the game state at each
    decision is identical; any divergence raises ReplayMismatch."""
    name = "replay"

    def __init__(self, records, strict=True):
        self.records, self.strict, self.i = list(records), strict, 0

    def __call__(self, messages, ctx):
        if self.i >= len(self.records):
            raise ReplayMismatch(f"decision {self.i + 1} ({ctx['kind']}) is not in the trace")
        r = self.records[self.i]
        self.i += 1
        if r["kind"] != ctx["kind"]:
            raise ReplayMismatch(f"decision {self.i}: trace has {r['kind']}, game asks for {ctx['kind']}")
        if self.strict and r["messages"][-1]["content"] != messages[-1]["content"]:
            raise ReplayMismatch(f"decision {self.i} ({r['kind']}): the prompt differs from the recorded one")
        if r.get("call_error"):
            raise RuntimeError(r["call_error"])
        return r["reply"]


class ChatPolicy:
    """An OpenAI-compatible chat endpoint: OpenRouter by default, or a local vLLM server.
    The API key is read from the environment and never logged."""

    def __init__(self, model, base_url="https://openrouter.ai/api/v1", key_env="OPENROUTER_API_KEY",
                 temperature=1.0, max_tokens=4000, reasoning_effort="low", timeout=180, retries=3, seed=None):
        self.name = f"chat:{model}"
        self.model, self.base_url, self.key_env = model, base_url.rstrip("/"), key_env
        self.temperature, self.max_tokens, self.effort = temperature, max_tokens, reasoning_effort
        self.timeout, self.retries = timeout, retries
        self.seed = seed
        self.usage = Counter()
        self.last = None            # the latest call's id, provider and tokens (for the decision log)
        self.progress = None        # optional file: one line per call

    def __call__(self, messages, ctx=None):
        key = os.environ.get(self.key_env)
        body = {"model": self.model, "messages": messages, "temperature": self.temperature,
                "max_tokens": self.max_tokens}
        openrouter = "openrouter.ai" in self.base_url
        if self.effort == "off":
            if openrouter:
                body["reasoning"] = {"enabled": False}  # thinking models answer directly
        elif self.effort:
            if openrouter:
                body["reasoning"] = {"effort": self.effort}
            else:
                body["reasoning_effort"] = self.effort  # vLLM / SGLang serving gpt-oss
        if self.seed is not None:
            body["seed"] = self.seed
        headers = {"Content-Type": "application/json"}
        data = {}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(f"{self.base_url}/chat/completions", json.dumps(body).encode(), headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=_ssl_context()) as r:
                    data = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code == 400 and ("reasoning" in body or "reasoning_effort" in body):
                    body.pop("reasoning", None)  # a model without reasoning settings: ask again without
                    body.pop("reasoning_effort", None)
                    self.effort = None
                    continue
                if e.code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    time.sleep(2 ** attempt + random.random())
                    continue
                raise RuntimeError(f"HTTP {e.code} from the model endpoint") from None
            except (urllib.error.URLError, TimeoutError):
                if attempt < self.retries:
                    time.sleep(2 ** attempt)
                    continue
                raise
        u = data.get("usage") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
        self.usage["completion_tokens"] += u.get("completion_tokens", 0)
        choice = data["choices"][0]
        msg = choice.get("message") or {}
        reasoning = msg.get("reasoning")
        if not reasoning and msg.get("reasoning_details"):
            reasoning = "\n".join(d.get("text") or d.get("summary") or "" for d in msg["reasoning_details"]
                                  if isinstance(d, dict)) or None
        self.last = {"id": data.get("id"), "model": data.get("model"), "provider": data.get("provider"),
                     "reasoning": reasoning,
                     "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                     "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                     "finish_reason": choice.get("finish_reason")}
        if self.progress:
            self.progress.write(f"{self.usage['calls']} {(ctx or {}).get('kind', '?')} "
                                f"{u.get('completion_tokens')} tokens {(choice['message'].get('content') or '')[:80]!r}\n")
        return (choice["message"].get("content") or "")

    def settings(self):
        return {"model": self.model, "endpoint": self.base_url, "temperature": self.temperature,
                "max_tokens": self.max_tokens, "reasoning": self.effort or "default", "seed": self.seed}


# ---------- evaluation ----------

def run_cups(policy, cups=10, seed=0, synced=True, trace=None, out_dir=None, label=None, run_meta=None,
             win_chance=0, human="IND"):
    """Play `cups` World Cups with `policy` captaining `human` (default IND); returns (summary, trace).

    Every decision is tagged with the run, the captain and its match; every match of every cup
    (human's and AI v AI) is kept as a full record. With out_dir, the run is written as a
    publishable folder (see records.py): manifest, decisions, matches, cups."""
    from cricket_captain import records
    from cricket_captain.tournament import FIXTURES, play_cup
    trace = trace if trace is not None else []
    meta = dict(run_meta or {})
    label = label or getattr(policy, "name", type(policy).__name__)
    run_id = meta.pop("run_id", None) or f"{time.strftime('%Y%m%d-%H%M%S')}-{label.split('/')[-1].split(':')[-1]}"
    stages, played, cup_results, match_rows = Counter(), Counter(), [], []
    for k in range(cups):
        start = len(trace)
        cup = play_cup(seed + k, captain=lambda: ModelCaptain(human, policy, trace),
                       pick_xi=model_pick_xi(policy, trace), choose=model_toss(policy, trace),
                       human=human, synced=synced, label=label, win_chance=win_chance)
        fixture = None
        for i, r in enumerate(trace[start:], start):    # the XI call opens each of the human side's matches
            if r["kind"] == "xi":
                fixture = r["fixture"]
            fid = r.get("fixture", fixture)
            r.update(seq=i, run_id=run_id, captain=label, cup_seed=seed + k, fixture=fid,
                     match_id=f"{run_id}:{seed + k}:{fid}")
        n_calls = Counter(r["fixture"] for r in trace[start:])
        for fx in FIXTURES:
            rec = cup.match_records[fx.id]
            match_rows.append({"run_id": run_id, "match_id": f"{run_id}:{seed + k}:{fx.id}",
                               "decisions": n_calls.get(fx.id, 0), **rec})
        stages[cup.human_stage()] += 1
        cup_results.append(cup_record(cup))
        for r in cup.results.values():
            if r["human"]:
                played["played"] += 1
                played["won"] += r["winner"] == human
    summary = summarize(policy, cups, stages, played, trace)
    summary.update(seed=seed, synced=synced, human=human, cup_results=cup_results, run_id=run_id)
    if out_dir:
        manifest = {
            "run_id": run_id, "created_at": meta.pop("created_at", None) or records.now(),
            "captain": {"team": human, "label": label,
                        "settings": policy.settings() if hasattr(policy, "settings") else None},
            "opponents": records.RULES_CAPTAIN + "; every side fields the XI it really played",
            "competition": "T20 World Cup 2024 from the Super 8: two groups of four, semi-finals, final",
            "cups": cups, "seeds": list(range(seed, seed + cups)), "synced_dice": synced,
            "code": records.code_version(), "simulator_version": records.simulator_version(),
            "data": records.DATA_CREDIT, "usage": dict(getattr(policy, "usage", {})) or None,
            "win_chance_rollouts": win_chance or None,
            "summary": {k: v for k, v in summary.items() if k != "cup_results"}, **meta}
        records.write_run(out_dir, manifest, trace, match_rows, cup_results)
    return summary, trace


def cup_record(cup):
    """One cup: final group tables, every match's teams, toss, scores and result, the champion."""
    from cricket_captain.tournament import GROUPS
    return {"seed": cup.seed, "champion": cup.champion, "india_reached": cup.human_stage(),
            "groups": {g: cup.standings(g) for g in GROUPS},
            "matches": {fid: {k: r[k] for k in ("a", "b", "winner", "text", "scores", "toss", "batting_first",
                                                "super_over", "human")}
                        for fid, r in cup.results.items()}}


def load_decisions(path):
    path = str(path)
    if path.endswith(".gz"):
        import gzip
        with gzip.open(path, "rt") as f:
            return [json.loads(line) for line in f]
    return [json.loads(line) for line in open(path)]


def replay(path, cups, seed, strict=True, **kw):
    """Re-run the cups of a recorded trace from its replies; returns (summary, trace)."""
    records = load_decisions(path)
    pol = ReplayPolicy(records, strict)
    summary, trace = run_cups(pol, cups, seed, **kw)
    if pol.i != len(records):
        raise ReplayMismatch(f"the replay used {pol.i} of {len(records)} recorded decisions")
    return summary, trace


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 3), round(min(1.0, c + h), 3))


def summarize(policy, cups, stages, matches, trace):
    by_kind = Counter(r["kind"] for r in trace)
    bad = Counter(r["kind"] for r in trace if not r.get("valid"))
    won = stages["Champions"]
    return {
        "policy": getattr(policy, "name", type(policy).__name__), "cups": cups,
        "cup_wins": won, "cup_win_rate": round(won / cups, 3) if cups else 0, "cup_win_ci95": wilson(won, cups),
        "stage_reached": dict(stages),
        "matches": matches["played"], "match_win_rate": round(matches["won"] / matches["played"], 3) if matches["played"] else 0,
        "decisions": dict(by_kind), "invalid": dict(bad),
        "invalid_rate": round(sum(bad.values()) / max(1, len(trace)), 4),
        "usage": dict(getattr(policy, "usage", {})),
    }


def load_env_file(path):
    """KEY=VALUE lines into the environment (values are never printed)."""
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--policy", choices=("rules", "random", "chat"), default="rules")
    ap.add_argument("--model", default="openai/gpt-oss-20b")
    ap.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY")
    ap.add_argument("--env-file", help="read KEY=VALUE lines (e.g. the API key) from this file")
    ap.add_argument("--effort", default="low", help="reasoning effort for reasoning models ('' to omit)")
    ap.add_argument("--temperature", type=float, default=1.0, help="sampling temperature (0: deterministic replies)")
    ap.add_argument("--request-seed", type=int, help="seed sent with every request")
    ap.add_argument("--cups", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--human", default="IND", help="team short code captained by the policy (default IND)")
    ap.add_argument("--trace", help="write every decision (prompt, reply, action) to this JSONL file")
    ap.add_argument("--confirm-spend", action="store_true", help="required for --policy chat (paid API calls)")
    ap.add_argument("--replay", help="re-run the cups of a recorded trace (no model calls) and check every prompt")
    ap.add_argument("--out-dir", help="write the publishable run folder here (default: runs/<run id>)")
    ap.add_argument("--win-chance", type=int, default=100,
                    help="playouts per over for India's win-chance curve in the match records (0: off)")
    a = ap.parse_args()
    if a.replay:
        summary, trace = replay(a.replay, a.cups, a.seed)
        print(json.dumps(summary, indent=2))
        print(f"replayed {len(trace)} decisions; every prompt matched the recording")
        if a.trace:
            with open(a.trace, "w") as f:
                for r in trace:
                    f.write(json.dumps(r) + "\n")
        return
    if a.policy == "chat":
        if not a.confirm_spend:
            raise SystemExit(f"--policy chat makes paid API calls (about 50 per match, {a.cups} cup(s) is "
                             f"roughly {a.cups * 4 * 50} calls). Re-run with --confirm-spend.")
        if a.env_file:
            load_env_file(a.env_file)
        policy = ChatPolicy(a.model, a.base_url, a.key_env, temperature=a.temperature,
                            reasoning_effort=a.effort or None, seed=a.request_seed)
    else:
        policy = RulesPolicy() if a.policy == "rules" else RandomPolicy(a.seed)
    t0 = time.time()
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{a.policy if a.policy != 'chat' else a.model.split('/')[-1]}"
    out = a.out_dir or str(pathlib.Path(__file__).resolve().parent / "runs" / run_id)
    if a.policy == "chat":
        pathlib.Path(out).mkdir(parents=True, exist_ok=True)
        policy.progress = open(pathlib.Path(out) / "progress.txt", "w", buffering=1)
    summary, trace = run_cups(policy, a.cups, a.seed, out_dir=out, run_meta={"run_id": run_id},
                              win_chance=a.win_chance, human=a.human)
    summary["seconds"] = round(time.time() - t0, 1)
    print(f"run folder: {out}")
    print(json.dumps(summary, indent=2))
    if a.trace:
        with open(a.trace, "w") as f:
            for r in trace:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
