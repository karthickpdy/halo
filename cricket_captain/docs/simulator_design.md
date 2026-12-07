# T20 captain simulator: design spec (draft, nothing built yet)

**Goal.** A ball-by-ball T20 match engine, fitted to real IPL data, in which a
language model makes the captain's decisions. It is used to (1) measure how good
current models are at captaincy, (2) generate SFT data, and (3) serve as a Halo
environment for RL. The demo: replay a real CSK final with the model as captain.

Data: Cricsheet IPL JSON (1,243 matches, 2008–2026, ODC-By, credit cricsheet.org).
Fetched by script into `cricket_captain/data/cricsheet/` (gitignored), not committed.

## Showcase matches (never used as training states)

| Match | Cricsheet id | Why |
|---|---|---|
| **2021 final, CSK 192/3 beat KKR 165/9** | 1254117 | Main replay. KKR 88/0 after 10 overs needing 105 off 60; Thakur's 11th over (2 wickets) started a collapse to 125/7. Decided by bowling changes. |
| 2023 final, CSK 171/5 (15 ov, D/L) beat GT 214/4 | 1370353 | Second replay. Tests the overs parameter and a revised target (read from Cricsheet, no DLS formula). |

## Splits (decided before fitting)

- **Player cards for a replay** use only balls dated before that match.
- **Training states:** seasons 2008–2022, both showcase finals removed.
- **Dev:** 2023 season (minus the final). Used for tuning and calibration checks.
- **Test:** 2024–2026 seasons. Sealed until the final evaluation.

## Engine

**State:** innings, ball, score, wickets, striker/non-striker with balls faced
(for the settling-in ramp), each bowler's overs used, target, free-hit flag,
batting order remaining.

**Rules:** toss; overs parameter (20 by default); powerplay overs (6 for 20, scaled
for shorter games); per-bowler quota = overs / 5; no consecutive overs by one
bowler; strike changes on odd runs and at over end; wides/no-balls rebowled;
free hit after a no-ball (no dismissal except run out); innings ends at all out,
overs done or target passed; super over on a tie (v2).

**Ball outcomes:** dot, 1, 2, 3, 4, 6, wide, no-ball, bye/leg-bye, wicket
(caught, bowled, lbw, run out, stumped).

**Ball model.**
`P(outcome) ∝ league(phase, outcome) × bat(batter, phase, vs pace/spin) × bowl(bowler, phase) × knobs(intent, field) × venue`.
Batter and bowler factors are odds ratios against the league for that phase,
shrunk toward 1 by empirical Bayes (a player with few balls looks average).
A settling-in factor lowers a batter's scoring and raises dismissal over their first ~10 balls.

**Latent knobs (not in the data).** Batting intent (4 levels) and field
(attacking/balanced/defensive) move along the run–wicket trade-off. They are fitted
so that the "typical" setting reproduces real IPL phase scoring and the trade-off
matches the data from high-required-rate states (where teams clearly attack).
This is the weakest assumption. If validation fails, v1 drops intent and keeps
only decisions the data records.

**Speed target:** ≥ 500 full simulated matches per second per core, standard
library only, so a decision can be graded by ~2,000 rollouts in a few seconds.

## Captain decisions (built in this order)

1. **v1 Bowling:** who bowls the next over, plus field setting. Hard constraints apply.
2. **v2 Batting:** intent each over; who goes in next after a wicket.
3. **v3 Toss:** bat or field.

The opposing captain is a rule-based policy copying typical IPL choices (the most
common bowler usage by phase, intent from the required rate).

**Interface:** text scorecard and player cards in, JSON out
(`{"bowler": "SN Thakur", "field": "attacking"}`). Illegal or unparseable answers
are recorded as errors and replaced by the default policy.

## Grading a decision

For each legal option, simulate N continuations (default policies afterwards)
and estimate win probability. **Regret** = best option − chosen option, with a
standard error of about 1 point at N = 2,000. This number grades models, labels
SFT data, and is the RL reward (the change in win probability per decision, minus
a penalty for illegal moves).

## Validation (thresholds fixed now, before any results)

1. **Replay:** with the real XIs, batting order and bowling changes, 10,000
   simulations of each showcase final. Pass if each real innings total lands
   between the 5th and 95th percentile, and real runs per phase (overs 1–6, 7–15,
   16–20) lie inside the simulated 90% range for at least 5 of the 6 innings-phases.
2. **Calibration (the main evidence):** from states sampled in the dev season,
   predict the batting side's win probability. Pass if the Brier score beats a
   logistic baseline on (runs needed, balls left, wickets left). Report a reliability plot.
3. **League shape:** simulated 2023 average first-innings score, boundary percentage and
   wickets per innings within 5% of the real 2023 season.

## Then

- **Probe:** about 300 v1 decision states from the dev season, competition models
  plus Gemini via OpenRouter (estimate ~$3–5, to be approved). Metrics: mean regret,
  illegal-move rate, no-answer rate. Reference: the real captain's choice in that state.
- **Train:** gpt-oss-20b, SFT on oracle-labelled states, then Halo environment GRPO
  (`EnvironmentBase` subclass). The compute plan and cost need approval first; the
  Halo example uses 8 GPUs.

## Open questions

- How should a mid-innings bowling change be shown to the model: the full scorecard or a compact table?
- Should we model impact players (2023+ rule)? Proposed: yes for the 2023 replay, as a fixed XII.
- Venue factor: fit per ground, or a single first-innings-par adjustment.
