# Project log

Decisions, checks and results, newest last. Numbers come from runs that can be
repeated with the commands shown.

## 2026-12-06 Direction

Post-train a model to captain a T20 match in a simulator fitted to real
ball-by-ball data. A simulator grades every decision automatically (change in
win probability), which suits both SFT labels and RL rewards. Track:
`ft-gpt-oss` (`openai/gpt-oss-20b`), since Halo has LoRA environment-GRPO recipes
for it. The model may change once the baseline shows where improvement is possible.

## 2026-12-06/07 IPL prototype engine and validation (CSK finals)

Ball model: league rates per competition, season, innings and phase; batting
position and settling-in factors per phase; empirical-Bayes batter and bowler
factors fitted only on matches before the simulated date.

Checks fixed in `docs/simulator_design.md` before fitting, and what happened:

1. First run: the 2021 final passed; the 2023 final failed badly (scoring era,
   and the replay held chase intent at "normal"). Fixed with per-season league
   rates and a chase-aware default intent.
2. First-innings totals still sat at the 97th percentile. A season-wide check
   showed simulated death overs about 19% low. The ball model itself
   under-predicted real death balls (8.4 vs 9.1 runs an over). Cause: league
   rates pooled across innings, and one settling-in curve for every phase. Fixed
   with per-innings rates and phase-specific position and settling factors.
3. The season-wide check then still read 7% low. Cause: every match in the check
   reused the same 20 seeds (effective sample of about 20 innings). With
   distinct seeds: 2021 −3.3%, 2023 −2.8% (pass, threshold 5%).
4. With form on the day added later (game layer, below), the replays of both
   finals pass every check: real first-innings totals at the 92.8th and 92.1st
   percentiles, chases at the 36th and 84th, all six phases inside the 90% bands
   (`python3 -m cricket_captain.replay --n 2000`). Form was added for the game,
   not tuned to pass these checks.

Known bias: simulated scoring runs about 3% low.

## 2026-12-07 Game redesign: India v South Africa, 2024 World Cup final

Srini's design: the player manages a team. Squad of 15 each (opponent's 15
visible, their XI hidden until the toss), pick an XI for the conditions, set
roles and the batting order, toss, then steer the match live: an aggression
setting per batter, a bowling plan with a plan and field per bowler, and
choosing the next batter after each wicket. Chance events and day form vary the
execution. The same decisions are exposed as JSON for a model.

Data: Cricsheet IPL plus T20Is between full members (684 matches, 154k legal
balls before the final). Player ratings are relative to the competition and
season they were earned in; the simulation plays at the scoring level of the
2024 World Cup before the final (15 full-member matches).

Hand-set, not fitted (`mechanics.py`, `squads.py`): batting hands and bowling
styles; aggression, plan and field effects; matchups (spin turning away or
into the bat, left-arm angle); pitch and dew; form on the day; dropped catches
and overthrows; dismissal-type shifts. Principle: the data already contains
typical captaincy and the tournament's usual conditions, so every default is
exactly neutral and the knobs describe deviations from typical.

Calibration (real full-member matches at the 2024 World Cup: first innings 145
runs, 7.6 wickets). Simulated India v South Africa with real XIs, 300 matches:

| Version | First innings | Wickets |
|---|---|---|
| First build | 120.2 | 8.81 |
| Neutral defaults, pitch relative to the tournament, mean-neutral form | 135.7 | 7.58 |
| Captains decide without seeing hidden form | 140.7 | 7.44 |
| Unknown form skips the form adjustment entirely | 141.4 | 7.38 |

Bugs found this way: the AI captain attacked by default and used attacking
fields, double counting behaviour already in the data; the slow-pitch knob
double counted the tournament's own conditions; form was not mean-neutral; the
AI picked bowlers using hidden form; projections shown to captains used a biased
"average form".

Captain's report: each logged human decision (bowler choice, new batter,
aggression change) is replayed from a snapshot with every alternative (60
rollouts each, common random numbers) to rank the options, then the chosen and
best options are re-measured on 120 fresh rollouts so the best option is not
flattered by noise.

Tests: `python3 -m unittest discover -s cricket_captain/tests -t .` (38 tests at last count,
including full matches through the HTTP API and the calibration band).

Uncertain attributes to check: Marco Jansen's and Bjorn Fortuin's batting hands.

## 2026-12-07 Captain's report was mostly noise

Srini's play-test report listed bowling changes in overs 5, 7 and 8 as "good calls:
win chance 100% from there". Two faults:

1. Noise. 60 win/loss rollouts per option give a standard error of about 6 points
   per option, while one bowling change moves the win chance by about 1 to 3 points.
   Seeds were shared between options, but the dice drifted apart after the first
   different draw, so the comparison gained little. A probe of one match showed
   swings like Jadeja 41% against Bumrah 28% for the first over.
2. Framing. A call "matched the best" whenever no option beat it, including when the
   match was already decided (every option near 100%), and good calls were listed by
   the chosen option's win chance rather than its margin over the alternatives.

Fixes:

- Synced dice (`Match.clone(synced=True)`): each delivery's dice depend only on
  (seed, innings, legal ball, illegal deliveries since), drawn from a small splitmix
  generator. Correlation of innings runs under two different opening bowlers: 0.60
  synced against 0.24 before. Standard error of a paired difference at 200 rollouts:
  about 1.9 points against 3.2. Rollout speed unchanged.
- Verdicts: rank options on 60 synced rollouts, then replay the chosen option, the best
  and the weakest alternative on 200 fresh synced rollouts. Costly: the best alternative
  is better by more than 2 points and 2 standard errors. Good: no alternative is
  measurably better and the chosen beats the weakest by more than 2 points and 2
  standard errors. Otherwise too close to call. Calls made with the live win chance
  under 3% or over 97% (or every option replaying there) are marked settled, not graded.
- Grading runs in a background thread during the match, in chunks under the game lock;
  the report page polls for progress.

Observed on two full matches with real rollout counts: 24 of 29 and 18 of 29 calls too
close to call, 4 and 5 good, none costly; most early bowling changes differ by 0 to 3
points. The report now says so instead of handing out verdicts.

Implication for training: single-decision win-chance rewards are weak and noisy at this
grain. Rewards for a model will need these paired, synced estimates, larger rollout
counts, or decisions that matter more (selection, death-over plans, chase tempo).

## 2026-12-08 World Cup mode: the 2024 Super 8, semi-finals and final

Srini's idea: evaluate a captain by how often it wins the World Cup. Decision: cup-win rate
is the headline evaluation; training uses single decisions and matches (a cup is about 5
matches and 150 decisions for one sparse signal).

Built (`tournament.py`): the real Super 8 groups, fixtures and grounds; points, then net run
rate (a side bowled out counts its full overs); super overs for ties (repeated if tied, the
side batting second bats first); semi-finals 1st v 2nd across groups; final in Bridgetown.
India is the human or model side; every other match is AI v AI. `play_cup(seed, captain)`
plays a whole cup without a person. Web game: a World Cup hub (next match, tables,
knockouts, results beside what happened in 2024) around the existing team sheet and match.

Data decisions:
- Ratings use matches before 2024-06-19 (the first Super 8 match).
- T20Is now include the USA's matches against full members (8 before the Super 8). USA
  players have thin records, shrink toward an average international player, and so are
  probably rated above their real level.
- Cricsheet publishes no Afghanistan matches. 9 of their 15 have IPL records (Rashid, Noor,
  Naveen, Farooqi, Gurbaz, Omarzai, Nabi, Mujeeb, Naib); the other 6 are average players.
  The team picker now rates specialist batters with no data as average, not as non-batters.
- Scoring level: first tried the World Cup matches before the Super 8, as for the final.
  The simulated first innings averaged about 120, because the group stage on record was
  mostly on low-scoring US pitches (first innings 113 there, 175 in the Caribbean). Now
  T20Is in the Caribbean from 2022-06 to before the Super 8 (20 matches, first innings 171),
  treated as flat pitches; slow, turning and green grounds score less than that.
- A squad mistake caught by cross-checking Cricsheet's person ids: "CJ Green" is Chris Green;
  Cameron Green is "C Green".

Checks (150 simulated cups): first innings by ground against 2024 reality:

| Ground | Simulated mean | Real 2024 first innings |
|---|---|---|
| Antigua (flat) | 174 | 194, 140, 196, 135 |
| St Lucia (flat) | 180 | 180, 163, 205 |
| Bridgetown (slow) | 146 | 181, 128, 115, 176 |
| St Vincent (slow) | 142 | 148, 115 |
| Tarouba (green) | 150 | 56 |
| Guyana (turning) | 146 | 171 |
| All | 160 | 164 (Super 8 and knockouts) |

Baseline, AI captain for India, 400 cups: India win 24.0% (West Indies 21.0, Australia
16.5, England 13.8, South Africa 11.5, USA 6.0, Bangladesh 4.2, Afghanistan 3.0). India
reach the semi-final or better 77% of the time. A whole cup simulates in about 0.1 s.

Squad attributes still to check are listed in `squads.TO_CHECK`. Fixture results shown for
reference were written from public records and do not affect the simulation.

## 2026-12-08 Model-captain interface (`llm_captain.py`)

The model makes the same five decisions as a person, from the same information as the web
game: XI (both squads with stats, conditions), toss, bowler/plan/field each over (with
projected runs and wicket chance per bowler and the matchups), each batter's aggression each
over (projections per level), and the next batter after a wicket. Replies must contain one
JSON object; parsing tolerates fences and prose and accepts names as written by people.
Unusable replies fall back to the AI captain and are counted. Every decision is logged
(prompt, reply, action, fallback) as evaluation evidence and training data.

Policies: `RulesPolicy` (the AI captain's choices written as model replies), `RandomPolicy`
(random legal answers), `ChatPolicy` (OpenAI-compatible: OpenRouter or local vLLM; key from
the environment, never logged; the CLI refuses paid calls without `--confirm-spend`).
Evaluation cups use synced dice, so two captains on the same seeds meet the same luck.

Checks:
- Lossless pipeline: the rules policy through prompts and parsing reproduces the AI
  captain's results exactly (20 cups, 0 differing results, 0 invalid replies).
- Floor and baseline, 60 cups on the same seeds (seed 1000):

| Policy | Cup wins | 95% CI | Match wins |
|---|---|---|---|
| Random answers | 4/60 (7%) | 3-16% | 44% |
| AI captain via text | 15/60 (25%) | 16-37% | 65% |

- Size: about 188 decisions per cup (44 a match). Prompt sizes about 470 (batting), 500
  (new batter), 670 (bowling), 1,280 (XI) tokens.
- The random policy found a crash: when specialists run out of legal overs a non-bowler is
  an option, and the prompt assumed a bowling style. Fixed.

Not yet run: any real model. The gpt-oss-20b baseline needs Srini's approval for the spend.
