"""Game mechanics layered on the fitted ball model. All HAND-SET, not fitted.

The fitted model says what a batter does against a bowler in a phase when both
play the way a typical side does. These knobs say how a captain's orders and the
conditions move that, as multipliers over LEGAL = 0, 1, 2, 3, 4, 6, W, bye.

Principle: the data already contains typical captaincy and the tournament's
typical conditions, so every default (balanced, mix, balanced field, the
tournament's usual pitch) is exactly 1. Knobs describe deviations from typical.
"""

import math

AGGRESSION = ("block", "rotate", "balanced", "attack", "hit_out")
AGGRESSION_TEXT = {
    "block": "Protect the wicket. Few boundaries, very few risks",
    "rotate": "Work singles and twos, hit only the bad balls",
    "balanced": "Play the situation like a typical international side",
    "attack": "Go after the bowling. More boundaries, more risk",
    "hit_out": "Swing at everything. Most runs, most wickets",
}
PLANS = ("stumps", "wide", "short", "mix")
PLAN_TEXT = {
    "stumps": "Attack the stumps: bowled and lbw chances, straight hits leak",
    "wide": "Wide outside off: hard to hit, fewer wickets, risk of wides",
    "short": "Bouncers and hard lengths: wickets or sixes",
    "mix": "Vary pace and length. The default",
}
FIELDS = ("attacking", "balanced", "defensive")
FIELD_TEXT = {
    "attacking": "Catchers in: more wickets, more boundaries leak",
    "balanced": "Standard field for the phase",
    "defensive": "Boundary riders out: give singles, save fours",
}

#                 0     1     2     3     4     6     W     bye
# Every non-default option is a fair trade of runs for wickets in the middle overs, at about 8
# runs a wicket (the rate the AI captain uses): no option is better everywhere. Which one pays
# depends on what a wicket is worth at that moment: wickets in hand, balls left, the target.
# Tuned 2026-12-09 after a hand-played tournament showed "stumps", the attacking field and
# "attack" each beat the default in every phase. Boundary character is hand-set; the remaining
# term (wicket risk for batting, boundaries for bowling) is solved for the fair trade.
#                 0      1      2      3      4      6      W      bye
AGG_KNOB = {
    "block":    (1.22, 1.00, 0.92, 0.90, 0.75, 0.50, 0.268, 1.0),
    "rotate":   (0.85, 1.30, 1.15, 1.00, 0.75, 0.55, 0.596, 1.0),
    "balanced": (1.0,) * 8,
    "attack":   (0.85, 0.90, 1.00, 1.00, 1.30, 1.60, 1.785, 1.0),
    "hit_out":  (0.80, 0.75, 0.90, 1.00, 1.50, 2.20, 2.428, 1.0),
}
PLAN_KNOB = {
    "stumps": (1.00, 1.00, 0.95, 1.00, 1.136, 1.136, 1.15, 1.1),   # full and straight: bowled, lbw, straight hits
    "wide":   (1.08, 1.08, 1.00, 1.00, 0.820, 0.820, 0.80, 1.0),   # wide yorkers: hard to hit, few wickets, wides
    "short":  (1.10, 0.90, 0.90, 1.00, 0.950, 1.300, 1.18, 1.0),   # bouncers: catches or sixes
    "mix":    (1.0,) * 8,
}
PLAN_WIDES = {"stumps": 0.8, "wide": 1.6, "short": 1.2, "mix": 1.0}
FIELD_KNOB = {
    "attacking": (1.00, 0.92, 0.95, 1.00, 1.262, 1.000, 1.15, 1.0),  # catchers in, gaps in the ring
    "balanced":  (1.0,) * 8,
    "defensive": (0.95, 1.12, 1.12, 1.00, 0.843, 0.872, 0.85, 1.0),  # boundary riders out
}
# Short balls punish hitters who swing, and reward bowlers against blockers.
SHORT_VS_HITTER = (1.0, 1.0, 1.0, 1.0, 1.0, 1.15, 1.15, 1.0)

# Matchups: ball turning away from the bat helps the bowler, turning in helps the batter.
_AWAY = (1.05, 1.00, 0.97, 1.00, 0.92, 0.90, 1.12, 1.0)
_INTO = (0.96, 1.00, 1.03, 1.00, 1.07, 1.10, 0.90, 1.0)
_ANGLE = (1.00, 1.00, 1.00, 1.00, 0.97, 0.97, 1.05, 1.0)   # left-arm pace angling across a right-hander
MATCHUP = {
    ("off", "L"): _AWAY, ("off", "R"): _INTO,
    ("leg", "R"): _AWAY, ("leg", "L"): _INTO,
    ("slo", "R"): _AWAY, ("slo", "L"): _INTO,
    ("lwr", "L"): _AWAY, ("lwr", "R"): _INTO,
    ("pace_l", "R"): _ANGLE,
}
MATCHUP_TEXT = {_AWAY: "turning away: bowler's matchup", _INTO: "turning in: batter's matchup",
                _ANGLE: "angle across: slight edge to the bowler"}

# Pitch: (spin knob, pace knob, extra pace knob in the powerplay)
_N = (1.0,) * 8
PITCH_KNOB = {
    "flat":    ((0.95, 1.0, 1.0, 1.0, 1.10, 1.12, 0.92, 1.0), (0.95, 1.0, 1.0, 1.0, 1.10, 1.12, 0.92, 1.0), _N),
    "slow":    ((1.06, 1.0, 0.97, 1.0, 0.92, 0.88, 1.05, 1.0), (1.04, 1.0, 1.0, 1.0, 0.95, 0.92, 1.0, 1.0), _N),
    "turning": ((1.08, 1.0, 0.95, 1.0, 0.85, 0.82, 1.22, 1.0), (1.0, 1.0, 1.0, 1.0, 1.05, 1.0, 0.95, 1.0), _N),
    "green":   (_N, (1.05, 1.0, 1.0, 1.0, 0.95, 0.92, 1.12, 1.0), (1.05, 1.0, 1.0, 1.0, 0.95, 0.90, 1.18, 1.0)),
}
DEW_SPIN = (0.92, 1.0, 1.05, 1.0, 1.10, 1.12, 0.85, 1.0)   # wet ball, second innings
DEW_WIDES = 1.3

# Form on the day: lognormal multipliers drawn once per player per match.
FORM_SD = 0.18
CHANCE = {
    "drop": 0.08,            # a sampled catch is dropped
    "overthrow": 0.012,      # a run turns into extra runs from a wild throw
}


_FORM_EXP = (0.0, 0.3, 0.3, 0.0, 1.2, 1.4, -1.0, 0.0)
_FORM_VAR = 2 * FORM_SD ** 2            # variance of log(bat_form / bowl_form)


def form_knob(bat_form, bowl_form):
    """Batter in form: more boundaries, fewer dismissals. Bowler in form: the reverse.
    Mean-neutral: averaged over random form, every multiplier is 1."""
    z = math.log(bat_form / bowl_form)
    return tuple(math.exp(e * z - e * e * _FORM_VAR / 2) for e in _FORM_EXP)


def form_label(form, balls):
    """What the crowd can see after a few balls (the true form stays hidden)."""
    if balls < 6:
        return "new"
    if form > 1.15:
        return "in great touch"
    if form > 1.03:
        return "looking good"
    if form < 0.87:
        return "struggling"
    return "settled"


def combine(base, knobs):
    v = list(base)
    for knob in knobs:
        for k in range(8):
            v[k] *= knob[k]
    s = sum(v)
    return tuple(x / s for x in v)


def _ratio(a, b):
    return tuple(x / y for x, y in zip(a, b))


def modifiers(*, aggression, plan, field, bowl_style, bat_hand, pitch, phase, innings, dew,
              bat_form, bowl_form, baseline_pitch="slow"):
    """All game-layer knobs for one ball, as a list of multiplier vectors."""
    knobs = [AGG_KNOB[aggression], PLAN_KNOB[plan], FIELD_KNOB[field]]
    if plan == "short" and aggression in ("attack", "hit_out"):
        knobs.append(SHORT_VS_HITTER)
    m = MATCHUP.get((bowl_style, bat_hand))
    if m:
        knobs.append(m)
    if bowl_style:
        spin = bowl_style in ("off", "leg", "slo", "lwr")
        if pitch != baseline_pitch:      # relative to the tournament's usual pitch
            sk, pk, ppk = PITCH_KNOB[pitch]
            bsk, bpk, bppk = PITCH_KNOB[baseline_pitch]
            knobs.append(_ratio(sk, bsk) if spin else _ratio(pk, bpk))
            if not spin and phase == 0:
                knobs.append(_ratio(ppk, bppk))
        if spin and dew == "heavy" and innings == 1:
            knobs.append(DEW_SPIN)
    if bat_form is not None and bowl_form is not None:   # None: unknown form, whose average effect is 1
        knobs.append(form_knob(bat_form, bowl_form))
    return knobs


def matchup_text(bowl_style, bat_hand):
    m = MATCHUP.get((bowl_style, bat_hand))
    return MATCHUP_TEXT.get(m, "neutral") if m else "neutral"
