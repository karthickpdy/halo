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

## 2026-12-09 A full World Cup played by hand through the API (as a model would)

Srini asked for a full tournament played through the web API and browser, decision by
decision, the way a model would. Cup seed 2024. India (my calls): beat Afghanistan by 5 runs
(149/9 v 144/8), Bangladesh by 9 wickets (108 all out, chased in 11.1 overs), Australia by
28 runs (195/4 v 167); lost the semi-final to South Africa by 117 runs (218/3 on a turning
pitch, India 101). South Africa beat the USA in the final. The hub, tables, bracket, end
screens and scorecards rendered correctly with no console errors.

Fixed:
- A level chosen at a wicket call reverted to auto at the next over (the call card always
  sent the auto level, so the server could not tell a choice from a default). Now an
  explicit choice stands as a standing order. Regression test added.
- After a winning chase the state still reported "need -4 off 53".
- End-of-match copy in the World Cup ("India lose their semi-final 2 match").
- The chat policy failed TLS verification with python.org Python on macOS; it now uses the
  same certificate fallback as the data download.

Found, not yet fixed (realism and interface):
1. The USA are far too strong: won Group 2 with 3 wins, beat England by 9 wickets, beat
   Australia in a semi-final (cup share 6% in the 400-cup baseline). Thin records shrink
   toward an average international player.
2. The AI's team selection drops obvious players: India suggestion without Rohit and Pant;
   Afghanistan without Naveen-ul-Haq and Farooqi (players with no data now outrank real
   bowlers); Australia without Starc and Zampa; Bangladesh without Shanto.
3. The captain's report compares a bowler with the plan and field you set against other
   bowlers on their own plans, so a plan choice can read as a bowler choice (Bumrah's
   death overs with stumps and a defensive field were "costly" against Kuldeep).
   Hypothesis, not yet checked.
4. Nothing compares plans and fields side by side (UI or prompt): projections show only the
   current plan.
5. Between overs, batting projections and wicket-call matchups are against the bowler who
   has just finished and cannot bowl next (UI only; model prompts are correct).
6. Two run-outs in one India innings and England twice bowled out under 65 in a few dozen
   cups: worth a frequency check, not yet evidence of a bug.

## 2026-12-09 Fixes after the hand-played tournament

What "the AI" is, for the record: the ball model is fitted statistics; the AI captain
(`DefaultCaptain`) and its team picker are hand-written rules; the language model is what we
will measure and train. The 24% cup baseline is the rules captain.

1. National-side shrinkage (`ballmodel.py`). Players are shrunk toward their national side's
   level (fitted from all its players' balls, itself shrunk toward the pool with 2,000
   pseudo-balls), not toward the pool. Players with no T20I record (IPL only) still shrink
   toward the pool. USA cup share 6.0% -> 3.8% before the other changes.
2. Real XIs (Srini: "simplify the AI, use the real 11"). AI sides play the XI they really
   played in that fixture (Cricsheet), or their latest World Cup XI before the date when the
   fixture did not happen. Afghanistan (not on Cricsheet) uses a usual XI written from
   memory. A late replacement not in our 15 (Kyle Mayers) is swapped for a squad player in
   the same batting role. The final's opponent plays its real XI when conditions are as on
   the day. The rules picker remains for random conditions and the "suggested XI".
3. Report: every bowler option is replayed with the plan and field used that over (grades
   the bowler alone); a plan or field the person set is graded as its own call ("tactics":
   each plan with the field kept, each field with the plan kept).
4. Plan and field projections side by side: under each button in the web game, and for each
   bowler option in the model's bowling prompt (prompt about 600 tokens at the death).

Fix 4 exposed a design flaw in the hand-set tactics: "stumps" and the attacking field beat
the default in every phase (+0.3 to +0.45 and +0.1 to +0.3 runs an over to the bowling side),
and batting "attack" beat "balanced" everywhere (+0.8 to +1.1 runs an over). A model trained
on this would learn to always attack: a loophole, not captaincy. Re-tuned so every
non-default option is a fair trade in the middle overs at 8 runs a wicket (the AI captain's
rate), keeping each option's character (block hits fewer boundaries, attack more) and solving
the remaining term. Each option now varies by about +-0.3 runs an over by phase; which one
pays depends on what a wicket is worth at that moment. Option values after tuning, per over,
at an average batter v bowler (runs gained by the side choosing it, wickets at 10/8/4 runs in
powerplay/middle/death):

| | Powerplay | Middle | Death |
|---|---|---|---|
| stumps / wide / short (bowling) | -0.09 / +0.19 / +0.22 | 0 / 0 / 0 | +0.04 / -0.06 / -0.15 |
| attacking / defensive field | -0.25 / +0.08 | 0 / 0 | +0.08 / +0.04 |
| block / rotate / attack / hit out (batting) | -0.21 / +0.01 / +0.17 / +0.18 | 0 | +0.41 / -0.17 / -0.24 / -0.31 |

Re-measured (400 cups, seeds 1000-1399): first innings mean 162 (real 164). Cup shares:
India 27.0, West Indies 21.2, South Africa 17.2, Australia 14.5, England 10.8, Afghanistan
4.5, Bangladesh 2.8, USA 2.0. Same 60 cups: AI captain via text 13/60 (22%), random answers
0/60 (match win 48%), so careless captaincy now costs more.

## 2026-12-09 Baseline: gpt-oss-20b captains India (OpenRouter, Srini approved)

Command: `scratchpad baseline.py` = `llm_captain.run_cups(ChatPolicy("openai/gpt-oss-20b",
reasoning_effort="low"), cups=2, seed=1000)`; trace in `runs/oss20b_baseline_trace.jsonl`
(not committed). 288 calls, 226,692 prompt and 43,007 completion tokens, 7.5 minutes.

| Captain (same two cups, seeds 1000-1001) | Cups | Stage reached | India matches won |
|---|---|---|---|
| gpt-oss-20b | 0/2 | Super 8, Super 8 | 1/6 (17%) |
| AI captain (rules, via text) | 0/2 | final, semi-final | 5/9 (56%) |

Two cups is a small sample (cup-win 95% CI 0-66%); the match-level gap is the signal.

What the model does differently (decision log):
- Batting: "attack" 121 times, balanced 80, hit out 11 (AI captain: balanced 251, rotate 59,
  attack 24). Tail-enders set to hit out. After the tactics re-tuning, attacking costs a
  fair price in wickets, so constant attack loses.
- Fields: attacking 38 of 115 overs (AI captain 3 of 177); plans mostly mix, stumps 17.
- XI: valid 5 of 6; sensible core, sometimes both keepers (Samson and Pant) and Jaiswal.
- Invalid replies 9/288 (3.1%): "plan": "balanced" (field vocabulary used for the plan) 5
  times, a batting reply missing its closing brace 3 times, one unusable XI.

Diagnosed error for training: aggression and attacking fields regardless of the situation
(wickets in hand, balls left, target). Reward to use: the paired, synced-dice rollout
comparison already built for the report.

## 2026-12-09 Model sweep before training (Srini approved the spend)

gpt-oss-20b, gpt-oss-120b, Gemma 4 26B-A4B, Qwen3.5-9B, Inkling-2-Small and GPT-5.6 Luna
(reference) on the same three cups (seeds 1000-1002, synced dice), through OpenRouter. Full
tables and interpretation: `docs/results.md`; data: `results/baseline/`.

Operational notes: Gemma and Qwen with low reasoning wrote about 2,000 thinking tokens a call
(Qwen toss call: 22.6 s, 2,183 completion tokens; with thinking off: 0.7 s), so they were
restarted with thinking off (`reasoning: {enabled: false}`). A first launch failed because zsh
does not split words in `set -- $pair`; nothing was sent. Total spend about $0.62.

Findings: three cups cannot rank captains on results (random answers won 5/10 matches; all
intervals about 20-90%). Reliability: invalid replies 0% (Inkling) to 6.0% (gpt-oss-20b).
Every model attacks far more than the rules captain (34-68% of batting calls against 9%);
Gemma and Qwen set attacking fields in 86% of overs, about as indiscriminately as random.

Record and replay: traces now carry cup seed, fixture and sequence; summaries carry every
match of every cup. `ReplayPolicy` rebuilds a run from its replies and checks every prompt;
all six sweep runs replay exactly (3,243 decisions); a changed reply is caught (test).

## 2026-12-09 Decision quality of every captain (`decision_quality.py`)

Every recorded in-match call rebuilt by replay and compared on the same luck with
one-at-a-time alternatives (rank on 40 synced rollouts, re-measure actual, AI captain and best
on 150 fresh ones; rest of the match played by the AI captain). Table and reading in
`docs/results.md`. Per call, against the AI captain: gpt-oss-20b -0.24 ± 0.13 points, Qwen3.5-9B
-0.23 ± 0.14, random -0.43 ± 0.17; gpt-oss-120b +0.03 ± 0.10, Gemma +0.10 ± 0.12, Inkling
+0.17 ± 0.10, Luna +0.14 ± 0.11. The AI captain itself gives away 0.31 ± 0.12 a call against
the best candidate. 30 minutes on 8 cores, no API cost.

## 2026-12-09 Publishable records (Srini: "properly attributed and logged ... everything we can publish")

Every run is now a folder: manifest (captain model id and settings, opponents, seeds, code
commit, simulator source hash, usage, cost, metrics), decisions (each tagged with run, captain,
match id and position; prompt, reply, action, validity, fallback; API call id and token counts
from now on), matches (all 15 per cup with captains, XIs, toss, scorecards, fall of wickets,
runs per over, every delivery) and cups (tables, results, champion). `records.py` builds them;
`run_cups(out_dir=...)` and the CLI write them. Web-game matches are archived to `runs/web/`
attributed to "person (web game)". The eight baseline runs were re-exported by exact replay
(identical results), with their original settings, dates, usage and call times; decision-
quality rows now link to run and match ids. Tests: attribution of every decision, scorecards
adding up in every match, rebuild from the decisions file, web archive written once.

## 2026-12-09 Reasoning text and win-chance curves in the records (for demos)

- `ChatPolicy` now keeps the model's reasoning text (OpenRouter `message.reasoning`, or
  `reasoning_details`) with each call's id, provider and token counts; it goes into the
  decision's `call` field. Checked with one real gpt-oss-20b call (113 reasoning tokens kept).
  The baseline sweep predates this, so its reasoning was not recorded and cannot be recovered.
- India's matches record India's win chance at the start of every over (100 playouts, AI
  captain continuing, separate dice so the match is unchanged; tested). The CLI measures it by
  default (`--win-chance 100`, about 30 s a cup). Added to all eight baseline runs by exact
  replay (98 India matches; deliveries asserted identical).

## 2026-12-10 SFT set-up and Modal smoke tests (Srini approved Modal; full run awaits cost OK)

- `sft_data.py`: training moments from 150 cups (seeds 2000-2149; dev = seed blocks 2000-2009 and
  2100-2109, all three behaviour captains), labelled by staged search with synced rollouts; the
  label is the best call when it beats the AI captain's by more than 1 point and 1.5 standard
  errors, else the AI captain's call. Pilot (2 cups): about 3.3 CPU-seconds per labelled moment;
  14% of in-match labels came from the search. Generation running.
- `evaluate.py`: the eval command. Held-out moments (seeds 5000+, prompts that appear in training
  excluded, no repeats), rebuilt exactly by replay; score = win chance gained over the AI
  captain's call per decision (200 synced playouts each). Works against vLLM or OpenRouter
  (`reasoning_effort` vs `reasoning`), with a request seed.
- Training on one B200 (Modal), not the recipe's 8 GPUs: LoRA (r 64, alpha 128) on attention and
  the expert MLPs, router trained; the recipe's embed_tokens/lm_head copies dropped (no new
  tokens; protects general ability). `train/sft-gptoss-20b-lora.yaml`, `train/modal_sft.py`.
- Smoke test 1 failed in under two minutes of GPU time: LoRA targets written as one comma string
  (YAML needs a list). Also found: a lone JSONL gets its first 100 rows held out as test, so the
  job now builds a train/test dataset with our dev cups as test.
- Smoke test 2 (20 steps, throwaway data): Halo patched all 24 MoE layers to its grouped expert
  layer at ep 1, expert LoRA trained, ~2 s per step at ~31k tokens (~15k tokens/s), loss 0.08 ->
  0.03, eval loss 0.031. Saves merge the expert adapters, so each checkpoint is the full 42 GB model.
- Modal prices (2026-12-10): B200 $0.002081/s (~$7.49/h), memory $0.00000222/GiB/s. Full run
  estimate: ~30-35 min, about $5-7. Smoke tests: about $2.

## 2026-12-10 SFT data, eval set and the SFT run

Data (`sft_data.py`, 150 cups, seeds 2000-2149, 3 h 15 min on 8 cores): 10,263 labelled
moments; 17.5% of in-match labels are search improvements over the AI captain's call (bowling
727, batting 611, new batter 297). Deduplicated to one example per unique prompt (896 train
repeats; 11 prompts had conflicting labels, settled by majority, tie to the AI captain's call),
dev prompts seen in train removed (40): train 8,002, dev 1,205; XI and toss collapse to 18 each.
About 5.7M training tokens (median example ~560 tokens). The generator gave no progress output
and ran 2.5x the pilot estimate (the pilot's cups were all AI-captain cups); fix next time:
write results per cup and report progress.

Eval set (`evaluate.py --build 40`): 838 held-out moments (seeds 5000-5039; bowling 370, batting
360, new batter 108), none of whose prompts is among the 9,207 training/dev prompts. Reference
scores (points of win chance per decision over the AI captain, 200 synced playouts): AI captain
+0.000 (sanity), random answers -0.231 ± 0.091.

SFT run (Modal, one B200, Halo 1.3.0 image, `train/modal_sft.py`): LoRA r 64 on attention and
expert MLPs, router trained, 2 epochs, 414 steps, 893 s of training, ~1.8 s per step. Train loss
0.227 at the first log, ~0.09 by step 20 (format), ~0.045 by the end; dev loss 0.0554 (step 200)
-> 0.0495 (step 400) -> 0.0495 (end): no overfitting. Saved merged as checkpoint-414 (42 GB) on
the Modal Volume. A one-off Modal client heartbeat timeout during training was retried and did
not interrupt the run. Cost about $3-4.

Eval serving (`train/modal_eval.py`): Halo's vLLM image on one H100, model served privately in the
container, the eval run against localhost. Two start-up fixes: Modal could not find Python in the
image (it ships python3 only; link added), and the gpt-oss reasoning parser is the cookbook's
plugin (/opt/gpt_oss_reasoning_parser.py), not a vLLM built-in. The base model is served in its
own mode (harmony template, low reasoning); the SFT model with its saved training template
(direct answer).

## 2026-12-10 Evaluation: base v SFT

Full eval on Modal (two H100s in parallel, ~20 minutes each, about $4): base -0.086 ± 0.043, SFT
-0.048 ± 0.039 points per decision over the AI captain (mean of 3 seeds per moment); paired SFT -
base +0.038 ± 0.051 (not significant). Invalid replies 4.8% -> 0.5%. Same call as the AI captain
25% -> 73%. SFT departures from the AI captain cost 0.18 ± 0.12 on average: the minority of search
labels was not learned. Seeds vary more than their standard errors because each seed resamples
the model at temperature 1. Table in docs/results.md.

## 2026-12-10 Temperature 0 eval, RL data, offline GRPO set-up

- Temperature 0 eval (Modal, 3 seeds): base -0.065 ± 0.053, SFT +0.026 ± 0.030; paired SFT - base
  +0.091 ± 0.048; invalid 5.8% -> 0.0%; SFT departures from the AI captain +0.31 ± 0.23 (69 per
  seed). The eval command now defaults to temperature 0.
- Halo's Modal guide has no recipe for environment/online GRPO (the rollout server needs its own
  container beside the trainer), so RL is offline GRPO: sample, score, train.
- RL moments (`rl_data.py`): 1,494 from seeds 3000-3059 (apart from SFT 2000s and eval 5000s;
  eval prompts excluded). `train/modal_rl_data.py`: vLLM samples 8 replies per moment from the SFT
  model at temperature 1 on an H100 (39 s for all), then a CPU-only container (32 cores, 5 min)
  scores every reply: win chance gained over the AI captain's call, 600 synced playouts per
  distinct call, common dice within a moment; unusable replies -20 points. Result: 11,952 replies,
  82 invalid, 2.62 distinct calls per moment, 291 moments (19%) with one distinct call. A 40-moment
  check at 200 playouts showed reward noise of about ±2 points per pair, hence 600.
- `train/offline-grpo-gptoss-20b-lora.yaml` + `train/modal_rl_train.py`: Halo offline GRPO from the
  SFT checkpoint, LoRA on attention and experts (router frozen), quantile-normalised advantages,
  dapo loss, no KL, log-prob floor, degenerate groups dropped.

## 2026-12-10 Offline GRPO, first attempt: no gain, format damage

Full run: 1,067 of 1,419 training groups kept (degenerate dropped), 534 steps, 3,559 s on a B200,
held-out policy loss 0.0119 -> 0.00057. Eval (temperature 0): +0.022 ± 0.048 points per decision,
GRPO - SFT -0.004 ± 0.043; invalid replies 9.0% (SFT 0.0%), mostly corrupted names, repetition
loops and broken JSON. Diagnosis in docs/results.md. Cost about $8-9 (longer than the 1.6 s/step
smoke test suggested: steps averaged ~2.6 s, and eval passes took ~30 s each).

## 2026-12-10 Offline GRPO, attempt 2: set-up

Hypothesis: attempt 1 damaged formatting because nothing anchored the policy to SFT and the learning rate was
high; within a group the 8 replies differ mostly in the player named, so pushing down below-average calls pushed
down the tokens that spell those names. Expected: with a KL anchor and a lower rate, invalid replies stay near
SFT's 0% and any gain in points per decision shows without the format cost.

- `train/offline-grpo-gptoss-20b-lora-kl.yaml` (attempt 1's config is kept unchanged): `kl_beta: 0.05`;
  LoRA on attention only (q/k/v/o, r 64), a plain PEFT adapter, so Halo scores the KL reference live with the
  adapters disabled, which is the SFT model itself (native expert LoRA would need a second resident reference);
  `learning_rate: 5.0e-06` (a quarter of attempt 1, the shipped offline GRPO recipes' rate); an adapter saved
  every 100 steps, all kept. Same groups file (`rl/sft-k8/groups.jsonl`), seed and batch as attempt 1.
- `train/modal_rl_train.py` takes `--config`; `train/modal_eval.py` takes `--lora name=dir,...` and serves the
  adapters over the SFT checkpoint on one vLLM server (vLLM 0.32 loads GptOss PEFT adapters; sinks stayed live in
  training, so no merge is needed), scoring each in turn.
- Plan: one full run (estimate ~$9-11 on a B200: attempt 1 took 3,559 s at ~2.6 s/step, plus the live reference
  forward), then the temperature-0 eval (3 seeds) on two checkpoints chosen from the training curves (~$2 each).
  If no checkpoint beats SFT, SFT is the submitted model and both GRPO attempts go in the writeup as findings.
- Setup checks re-run this session: origin private, base_commit in `competition`, branch descends from it,
  public fork present. The competition tip moved to Halo 1.3.1 on Dec 9; our base_commit is on 1.3.0, so the
  jobs keep the 1.3.0 images and no merge is needed.

## 2026-12-10 Offline GRPO, attempt 2: result (done)

Ran as planned (`train/offline-grpo-gptoss-20b-lora-kl.yaml`, Modal B200, 534 steps, about 30 minutes of
training, about $10 with start-up and eval passes; adapters every 100 steps on the Volume). Held-out metrics at
steps 50 / 150 / 300 / 534: eval loss 0.0174 / 0.0130 / 0.0088 / 0.0067; log-prob of positive-advantage replies
-0.68 / -0.71 / -0.74 / -0.747; of negative-advantage replies, unclamped, -0.71 / -0.74 / -0.76 / -0.772;
KL to SFT on positive replies 0.051 / 0.026 / 0.017 / 0.016. Reading: the falling loss came mostly from the
min-log-prob floor ramping (the clamped negative log-prob is not the model's), not from the policy moving; the
KL anchor kept the model next to SFT. Cup eval (300 cups, below): level with SFT, invalid replies 0%: the anchor
fixed attempt 1's format damage but the per-call objective found little to learn. Per-decision eval of these
adapters not run (spent on the cup eval instead).

## 2026-12-10 Rethink: train on match results, not single calls (decision and plan)

Srini questioned the set-up: the per-decision GRPO scores each call as "this call, then the rules captain plays
the rest", from SFT's own samples, offline. It cannot learn multi-call plans, cannot find calls SFT never
samples, and no match or cup result had been measured since training. Agreed plan:
1. Cup eval: base, SFT and GRPO attempt 2 (final adapter) over 300 World Cups each (seeds 6000-6299, synced
   dice, temperature 0), the AI captain on the same cups locally; paired cup-by-cup comparison
   (`cup_compare.py`, bootstrap 95% intervals). `train/modal_eval.py::cups_main` runs many cups in parallel
   against one vLLM server; `llm_captain.py` gained `--temperature` and `--request-seed`.
2. Self-play (reward-filtered self-training, ReST/RAFT): play fresh cup seeds 8 times each at temperature 1
   on synced dice; per India match, advantage = result - mean over the plays; each distinct (prompt, reply)
   is credited with the summed advantage of the plays that made it (calls all plays made alike cancel);
   positive ones become SFT rows (`selfplay_data.py`), mixed with SFT rows against format drift; SFT continues
   from the current checkpoint (`train/modal_sft.py --base-model`). Repeat. Eval on the held-out cups.
- Environmental GRPO (Halo's multi-turn RL with a rollout server) was considered: Halo supports custom
  environments, but on Modal only unmerged community recipes exist (whitecircle/halo#447, #453), tested on
  online GRPO, not environmental; judged too risky before the cutoff. Next step for the writeup.
- Overnight authorization (Srini, 2026-12-10): up to $30 more of Modal spend, 2-3 runs, self-correcting, aim
  for candidate models by morning. Modal's metered total at authorization: $30.19 this month (credits).
- Self-play seeds: round 1 7000-7063, round 2 7100-7163 (apart from SFT 2000s, RL 3000s, eval moments 5000s,
  baseline cups 1000s, cup eval 6000s).
- Infra lesson (01:07 PT): a network drop on the laptop killed all three running Modal jobs (`modal run` stops
  the app when its client fails, and `--detach` did not save a run whose local entrypoint was blocked on
  `.remote()`). Fixes: the cups job resumes (skips cups whose run folder is complete); new launchers
  `modal_eval.py::cups_spawn` and `modal_sft.py --spawn` start the job with `.spawn()` under `--detach` and exit,
  so the job finishes in the cloud; results are read from the Volume. Kept the Mac awake for the night.
  Cups completed before the drop were kept (SFT 246, GRPO 247, base 192 of 300), so the loss was ~25 min of
  three containers.

## 2026-12-10 Cup eval: base, SFT, GRPO attempt 2 and the AI captain over 300 World Cups

Seeds 6000-6299, synced dice (every captain meets the same luck ball for ball), temperature 0, India captained
from the Super 8; the rest of the field is the AI captain. Paired = cup by cup on the same seeds, bootstrap 95%.

| Captain | Cups won | India matches won | Invalid replies |
|---|---|---|---|
| gpt-oss-20b base (low reasoning) | 34/300, 11.3% [8%-15%] | 665/1187, 56.0% [53%-59%] | 2.7% |
| SFT | 67/300, 22.3% [18%-27%] | 795/1243, 64.0% [61%-67%] | 0.0% |
| GRPO attempt 2 (final adapter) | 63/300, 21.0% [17%-26%] | 804/1247, 64.5% [62%-67%] | 0.0% |
| AI captain (rules) | 73/300, 24.3% [20%-30%] | 803/1251, 64.2% [62%-67%] | 0.0% |

- SFT v base, paired: cup wins +0.110 per cup [+0.053, +0.170], India matches won +0.433 per cup
  [+0.250, +0.620]. Training doubled the cup-win rate and the result is well outside noise.
- GRPO attempt 2 v SFT: cup wins -0.013 [-0.050, +0.027], matches +0.030 [-0.067, +0.127]: no difference,
  as the per-decision eval suggested (the KL anchor kept it close to SFT; it did not damage formatting).
- SFT v AI captain: cup wins -0.020, matches -0.027, both intervals span zero: SFT plays at the rules' level.
  The target for self-play is above SFT and the rules.
- Results: `results/cups/cups300/<captain>.json` (per cup); raw run folders (every decision and match) on the
  Modal Volume under cups/cups300/. Cost about $11 for the three model captains (including a restart).

## 2026-12-10 Self-play round 1: plays and selected data

SFT played seeds 7000-7063, 8 plays each (request seeds 0-7) at temperature 1: 512 cups, 2,065 India match
plays, India won 61.5% (temperature 1 plays a little worse than temperature 0's 64%). Of 313 matches played by
two or more plays, 209 split (67%), 66 were won by every play, 38 lost by every play. 60,938 distinct
(prompt, reply) calls in split matches; 34,985 had positive credit, but most of it small (a call in one
winning play of a mostly-won match), so round 1 keeps credit > 0.4: 7,421 calls (bowling 3,200, batting
3,157, new batter 825, XI 150, toss 89), plus 2,000 random SFT rows against format drift; 2 rows dropped as
eval prompts. `results/selfplay/round1/stats.json`; the 27 MB train.jsonl stays out of git (Hugging Face later).
Training: SFT from checkpoint-414, LoRA as in SFT, 1 epoch, learning rate 5e-5 (half the SFT rate).

## 2026-12-10 Self-play round 1: result (no change) and diagnosis

Round 1 (checkpoint-249: 249 steps, 11 minutes; dev loss 0.0496, SFT's was 0.0495) over the same 300 cups:
22.0% cups [18%-27%], 63.6% India matches [61%-66%], invalid 0.0%. Paired with SFT: cup wins -0.003 per cup
[-0.047, +0.040], matches won -0.010 [-0.113, +0.090]. No change.

Diagnosis (free, from the plays): of 59,689 distinct prompts in split matches, only 864 (1.4%) were met by
more than one play with different replies; 490 of those had an outcome gap (XI 187, bowling 128, toss 96,
batting 54, new batter 25). Once plays diverge, every later position is unique to its play, so nearly all the
credit was a whole match's result spread over positions never compared with an alternative. With match results
carrying much reshuffled luck, round 1 amounted to imitating SFT's own samples: the expected outcome is no change.
The design fault is the credit assignment, not the training settings, so pushing the same data harder (more
epochs, higher rate) is not expected to help, and a round 2 from round 1 would repeat it.

What would fix it: branching self-play, i.e. replay a position with different calls and let the model itself play
on from each (per-decision credit with the model's own continuation), or environmental GRPO with a learned
baseline. Both cost many more model calls per decision. Not started overnight: stopped spending at about $15 of
the $30 authorized (Modal metered $45.35 at 11:30 PT v $30.19 at authorization) to let Srini choose.

Candidates for the morning: SFT (checkpoint-414) is the model to submit: doubles the base's cup-win rate, 0%
invalid, per-decision +0.026 v base -0.065 at temperature 0. GRPO attempt 2 and self-play round 1 are level with
it and add nothing measurable.

## 2026-12-10 Search-focused SFT: set-up (Srini: "Let's do two ... Just do it")

Why: every trained captain so far plays at the rules' level. SFT copied labels that were 82.5% the AI captain's
own call; the search found better calls in only 17.5% of moments (1,378 train prompts after dedup, mean gain
+5.1 points of win chance over the rules call, each confirmed on 200 fresh paired rollouts at > max(1 point,
1.5 SE)). At temperature 0 SFT departs from the rules in about 8% of calls, and those departures gain. Hypothesis:
more of these labels, and a larger share of them, teach the model the search's better calls; the standard calls
in the mix keep it from departing everywhere. Prediction: more departures, a per-decision gain, and at best a
small cup-win gain that 300 cups may not resolve (a 3-point gain is inside the ±4.5-point paired interval).

Plan: (1) `sft_data.py` gains `--seed0`; 400 more cups on fresh training seeds 2150-2549 (clear of eval 1000-1999
and 5000+, RL 3000+, cups 6000+, self-play 7000+) on Modal CPUs (`train/modal_data.py`, 64 cores, about an hour,
about $4). (2) `focus_data.py`: old and new train sets, one example per prompt, eval and dev prompts dropped,
every search label plus standard calls so search is 40% of rows. (3) SFT from checkpoint-414, learning rate 5e-5,
2 epochs, dev = the original SFT dev set. (4) The same 300-cup eval, paired with SFT.
First launch failed at once (the Volume folder did not exist; cents); relaunched with the folder created.
Data (done): 400 cups, seeds 2150-2549, 1,929 s on 64 Modal cores: 24,559 train and 2,815 dev moments; search
labels bowling 1,774, batting 1,675, new batter 746 (15.3% of in-match labels). Mix (`results/focus/stats.json`):
29,850 train prompts after dedup across old and new data, 82 dropped as eval or dev prompts; all 5,028 search
labels (mean gain over the rules call +5.0 points) plus 7,542 standard calls = 12,570 rows, 40% search; checked: no
prompt shared with the eval set or the SFT dev set. Modal metered $47.66 before training ($17.5 of the $30 used).
Training launched: run cricket-captain-focus-sft, 2 epochs, learning rate 5e-5, from checkpoint-414.

## 2026-12-10 Search-focused SFT: result

Training (done): 648 steps, 23 minutes on one B200; train loss about 0.076-0.079 (search labels are harder to fit
than the AI captain's calls); dev loss on the original SFT dev set 0.0517 / 0.0502 / 0.0493 / 0.0491 (SFT ended at
0.0495), so no loss on the standard calls. Final checkpoint-648 (merged) on the Volume.

Per-decision eval (838 held-out moments, temperature 0, 3 seeds): +0.016 ± 0.029 points per decision over the AI
captain (seeds +0.026, -0.008, +0.030; SFT +0.026 ± 0.030); paired with SFT -0.010 ± 0.013: no difference. Same
call as the AI captain 94-95% (SFT 92%); departures per seed 46 (SFT 69), gaining +0.29 ± 0.34 each (SFT +0.31).
The prediction (more departures) was wrong: it departs less on these moments. Likely reason: many search labels are
near-ties just over the 1.5 SE bar, so similar positions carry different "best" calls and the consistent signal is
still the rules' call. Not tested.

300-cup eval (same seeds 6000-6299, temperature 0): 75/300 cups, 25.0% [20%-30%]; 829/1264 India matches, 65.6%
[63%-68%]; invalid 0.0%. Paired with SFT: cup wins +0.027 per cup [-0.020, +0.073], matches won +0.113 per cup
[-0.007, +0.237]. Paired with the AI captain: cup wins +0.007 [-0.050, +0.060], matches +0.087 [-0.047, +0.220].
Highest of every captain on both measures, but no interval excludes zero: the match-win gain over SFT is just
short of the 95% level. Per-decision and cup results do not agree on mechanism (fewer departures, more wins), so
the cup gain may be noise; a second set of 300 cups on fresh seeds (about $6 for it and SFT) would settle more.
Not run: spend stopped at Modal metered $55.02, $24.8 of the $30 authorized.

Candidates: focus-sft checkpoint-648 (best measured, not significantly above SFT) and SFT checkpoint-414 (the
established one). Both 0% invalid.

## 2026-12-11 Diagnosis: why nothing beats the rules (Srini: "is there a problem in the simulator, reward or setup?")

All CPU, no spend. Scripts kept with the results (`results/diagnosis/`).

1. The simulator's levers matter. Same 300 cups (6000-6299): random legal calls win 26/300 cups (8.7%) and
   566/1124 India matches (50.4%); the AI captain 24.3% / 64.2%; paired, random - rules = -0.79 matches per cup
   [-0.99, -0.59]. Captaincy moves the match-win rate by 14 points between random and the rules.
2. What 300 cups can detect. SFT's and the rules' matches won per cup correlate 0.64 on the same seeds (synced
   dice pair them, but one different call reshuffles what follows). The paired difference has SD 1.14 matches
   per cup, so the 95% interval on 300 cups is about ±0.13 matches per cup, about ±3 points of match-win rate;
   80% power needs about +4.4 points. A per-decision gain like SFT's (+0.026 points over about 34 live calls a
   match, under 1 point a match) is invisible to any cup eval we can afford.
3. The SFT labels are real but inflated and too few. 396 positions from AI-captain cups on unused seeds
   2600-2639; the training labeller run exactly as in training, then each label re-measured against the rules
   call on 1,000 fresh synced playouts: 55 positions (14%) got a search label; claimed gain +4.93 points, retest
   +1.98 ± 0.38 (45 of 55 positive). Cause: the labeller picks the best of the top 3 and tests it on the same
   200 playouts (selection on the measuring sample), with SE about 2.2 points, against true gains of 1-2 points.
4. The headroom above the rules is large and almost unused. At the 327 live positions (rules win chance 2-98%),
   every candidate ranked on 300 playouts and the top one re-measured on 1,000 fresh ones (cross-fitted, no
   selection bias): +0.69 ± 0.10 points per decision over the rules (bowling +0.69, batting +0.33, new batter
   +1.93); the rules call is the best one at only 10% of positions; best minus worst candidate median 4.0
   points. SFT's per-decision gain (+0.026) is about 4% of this. The labeller's "when unsure, play the rules
   call" turned the 90% of positions where the rules call is not best into rules labels: SFT learned the rules.
5. GRPO's groups (1,494 moments, SFT samples at temperature 1): 77% of sampled calls were the rules call (reward
   exactly 0), 20% of groups had one distinct call (no signal), and where calls differed the median best-worst
   gap was 1.17 points against a paired SE of about 0.8 points at 600 playouts. Little exploration and a reward
   gap near its own noise: GRPO had almost nothing to learn from.
6. Self-play round 1 (from the earlier entry): match-level credit, 1.4% of positions ever compared: noise.

Not yet known: whether the per-decision headroom adds up over a match. Test running: a search captain (every
candidate ranked on 100 playouts at every India decision, the AI captain otherwise) over cups 6000-6047.
Search captain (stopped by Srini after 8 of 48 cups, about 18 minutes a cup per core): on cups 6000-6007 it won
3/8 cups and 29/38 India matches (76%), the AI captain 1/8 and 20/34 (59%), search-focused SFT 2/8 and 22/35
(63%), departing from the rules call at 70-90% of its decisions. Eight cups are too few for a conclusion; the
direction agrees with the per-decision headroom. `results/diagnosis/search_captain_8cups.json`.


## 2026-12-11 Simulator physics upgrade, Gate 1–3 validation, and Expert Iteration pipeline

### Root-cause audit of the original simulator and prior methods

Before running further GPU training, audited `results/decision_quality/rules_decisions.jsonl.gz`,
`results/sft/labels_train.jsonl.gz`, `ballmodel.py`, `mechanics.py`, `engine.py`, and `llm_captain.py`:

1. **Tailender-promotion loophole (`ballmodel.py` + `engine.py`):** `self.bat[batter]` was fitted
   relative to `pos_bucket(actual_slot)` (shrunk toward `1.0`, `BAT_PRIOR=200`), and `base_probs()`
   passed the *live* match slot (`card.position`). Promoting a tailender with thin batting history
   (`JJ Bumrah`, 41 balls, `usual_pos=3`) to `#5` multiplied `pos_bucket(5) × ~1.0`, turning him
   into an international `#5` batter (`SR 87.9, 20.2 balls/out` vs Rabada — close to `HH Pandya`
   `91.9 / 23.0`). In `rules_decisions.jsonl.gz`, 3 of the 5 positive `>2% & 2 SE` `new_batter`
   departures sent Bumrah in ahead of Jadeja, Kuldeep, or Arshdeep.
2. **Flat bowling/field mechanics and missing real T20 levers:** In `rules_decisions.jsonl.gz`
   (498 live decisions, 150 fresh rollouts), `DefaultCaptain` had 23 positive (`4.6%`) vs 10
   negative (`2.0%`) calls at `> max(2%, 2 SE)`. Bowling was `7 positive vs 5 negative` with
   **0/23 field changes** and **2/23 plan changes**: `mechanics.py` had tuned tactics to break even
   at 8 runs/wicket (`DefaultCaptain`'s exact `WICKET_RUNS = 8.0`). Meanwhile `ballmodel.py` had no
   bowler-by-phase or batter-vs-pace/spin splits (`bowl_roles` was prompt text only), `prompt_batting`
   hid the bowler's `plan` and `field`, and `mx.form_label()` was never shown in prompts.
3. **Multiple-testing inflation in `sft_data.py`:** `label()` ran `CONFIRM=200` on `top[:3] + rules`
   and picked `max(keys)` on that same batch at `1.5 SE`, producing 17.3% `"search"` labels
   (including 413/606 bowling search rows changing `plan`/`field`) even though `rules_decisions`
   showed almost no genuine `plan`/`field` signal.

### Approaches evaluated and discarded (for the writeup)

| Approach | Status | Reason / Observed evidence |
|---|---|---|
| Offline GRPO v1 (no KL, LR `2e-5`) | **Discarded** | Corrupted player names (`"Jas"`, `"Suryak Kumar Yadav"`) because 90% of JSON tokens are shared so negative advantages hammer name tokens; invalid replies `0% → 9.0%`; `-0.004 ± 0.043` vs SFT. |
| Offline GRPO v2 (KL `0.05`, LR `5e-6`) | **Discarded** | Fixed format (`0%` invalid), but `77%` of SFT samples were rules calls (reward 0), `20%` degenerate groups, and noisy 1.17-pt best-worst gaps near SE (`~0.8` pts); `21.0%` cups vs SFT `22.3%`. |
| Self-play round 1 (ReST/RAFT, 512 cups) | **Discarded** | Whole-match credit assignment failed: once plays diverge after over 1, only `1.4%` (`864/59,689`) of positions were ever compared across >1 reply; `22.0%` cups vs SFT `22.3%`. |
| Search-focused SFT (40% `sft_data.py` mix) | **Discarded** | Selection bias on `CONFIRM=200` (`max` of 4 at `1.5 SE`) inflated claimed gains (`+4.93` → `+1.98` on retest); per-decision `-0.010 ± 0.013` vs SFT (`25.0%` cups, inside noise). |
| Pivot to Tanglish post-training | **Discarded** | Large base headroom (`inkling-2-mini 0.52/2`), but 44 references unreviewed by a Tamil speaker, no train/test set built, no Halo online GRPO for Mini, and Cricket already had full infra with <72h left. |
| Rewrite from scratch as crunch-time-only game | **Discarded** | High engineering risk before Dec 13 cutoff and loses full World Cup comparability / web demo; upgrading existing physics + $V(s)$-guided Expert Iteration achieves high SNR without discarding the engine. |
| Naive "no default-to-rules" argmax distillation | **Discarded** | On flat/tied overs, taking `argmax` of noisy 200-rollout estimates injects random coin-flip labels into SFT; cross-fitting estimates value cleanly but does not stop random argmax selection on ties. Replaced with single-nominee cross-fit gating (`exit_data.py`). |
| First draft of situational `mechanics.py` | **Discarded (Gate 1)** | `FIELD_ATTACK_VS_VULN` gave both more wickets and fewer boundaries, and `PLAN_WIDE_VS_HIT` stacked too strongly, creating fixed-tactic loopholes (`fixed field=attacking 42%` cups, `fixed plan=wide 39%`). Rebalanced so every fixed tactic loses to `DefaultCaptain`. |
| Pure linear-$V(s)$ labeling (no full-match confirm) | **Discarded (Gate 3)** | Linear $V(s)$ over-valued keeping wickets in over 19 and desperate chases (`85 off 35`), recommending `block` (`-0.1%` to `-1.6%` on 400 full-match rollouts). Kept $V(s)$ strictly as Stage-1 nominee ranker + Stage-2 fresh full-match confirmation, and switched $V(s)$ to effective wickets `min(wl, max(1, overs_left+1))`. |

### Changes implemented (CPU-verified, no GPU spend)

- **`ballmodel.py`:** Known batters use intrinsic `usual_pos[batter]` in `base_probs()` (kills the
  tailender-promotion loophole); added empirical-Bayes residual factors `bowl_phase[(bowler, phase)]`
  (`BOWL_PHASE_PRIOR=180`) and `bat_style[(batter, is_spin)]` (`BAT_STYLE_PRIOR=150`).
- **`mechanics.py` & `engine.py`:** Added default-neutral situational field & plan counterplay:
  attacking field hunts new (`<6` balls) and tail batters but leaks against settling/set batters;
  defensive field protects boundaries vs set batters outside powerplay but cannot protect boundaries
  in the powerplay (2-outside-circle rule) and gifts singles/safety to new/tail batters; `stumps`,
  `wide`, `short` have counterplay + `last_plan` predictability penalty vs settled batters.
  `DefaultCaptain` left untouched.
- **`llm_captain.py`:** Exposed bowler's active `plan` & `field` in `prompt_batting`, batter state
  (`[new]/[settling]/[set]/[tail]`) and `mx.form_label()` cues after 6+ balls, powerplay field rule
  and `last_plan` in `prompt_bowling`, and `human=` multi-team support in `run_cups()`.
- **`value_model.py` & `exit_data.py`:** Pure-Python Newton-IRLS win-probability surrogate $V(s)$ +
  multi-team Expert Iteration generator (default trains on `IND ENG WI BAN AFG USA`, holding out
  `SA` and `AUS` for fresh-team generalization eval). Uses $V(s)$ for Stage-1 single-nominee
  selection, fresh full-match synced rollouts (`CONFIRM=250`) for unbiased Stage-2 confirmation
  (`search` if `gain > max(1.5%, 1.8 SE)`, `anchor` if `<= 0.5%`, else drop ambiguous tie), and
  built-in deterministic deduplication and dev/eval exclusion.

### Completed CPU verification (Gates 1–3)

- **Unit tests:** Full suite passed `76/76` after physics edits; 14/14 targeted tests including new
  mechanics, tailender-fix, prompt-visibility, `ValueModel`, and `exit_data` tests passed.
- **Gate 1 (60 synced World Cups, seeds 8000–8059, zero loopholes + realism):**
  - Tailender fix: `JJ Bumrah` at `#5` = `SR 55.8, 14.1 bpo` (was `87.9 / 20.2`); `V Kohli 102.0 / 25.6`,
    `SA Yadav 115.3 / 21.6`.
  - Fitted pace vs spin SR: `S Dube` `140.6` pace / `160.4` spin; `RG Sharma` `177.2` pace / `145.2` spin.
  - 1st-innings average: `158.8` (real Super 8: `164`).
  - Zero loopholes: `DefaultCaptain` `65.5%` matches (`18.3%` cups) beat every fixed tactic:
    `plan=stumps 48.0%`, `wide 51.1%`, `short 55.4%`, `field=attacking 61.7%`, `defensive 65.3%`,
    `agg=block 33.0%`, `rotate 48.9%`, `attack 59.3%`, `hit_out 53.6%`.
  - Situational tactics (Srini predicted situational field would be largest — confirmed):
    `situational field only` **`71.3%`** matches / `38.3%` cups; `situational plan only` `67.7%` /
    `35.0%`; `situational field+plan` **`72.6%`** matches / `40.0%` cups.
- **Gate 2 (100 synced World Cups, seeds 8000–8099, `ValueSearchCaptain` vs `DefaultCaptain`):**
  - $V(s)$ fitted on 47,089 inn1 + 40,358 inn2 states in 31s; held-out Brier `0.1758` (inn1), `0.0966` (inn2).
  - **IND (100 cups):** `DefaultCaptain` `23.0%` cups / `66.0%` matches → **`ValueSearch ALL` `38.0%` cups (`+15.0% [+4.0, +26.0]`) / `72.5%` matches (`Δ/cup = +0.45 [+0.17, +0.73]`)**.
  - **IND ablations (60 cups):** `BOWLING only` **`45.0%` cups (`+26.7% [+11.7, +41.7]`) / `73.7%` matches**; `BATTING only` **`36.7%` cups (`+18.3% [+5.0, +31.7]`) / `71.7%` matches**; `NEW_BATTER only` `25.0%` cups / `65.9%` matches (`Δ/cup = +0.02 [-0.33, +0.33]`, confirming tailender loophole is gone).
  - **SA held-out team (100 cups):** `DefaultCaptain` `18.0%` cups / `55.1%` matches → **`ValueSearch ALL` `27.0%` cups (`+9.0% [-2.0, +20.0]`) / `66.3%` matches (`+11.2%`, `Δ/cup = +0.62 [+0.34, +0.90]`)**.
- **Gate 3 (400-rollout full-match confirmation on top 10 prompt departures across IND & SA):**
  - All 4 bowling departures confirmed positive and readable straight from the prompt (e.g., AFG 75/8 vs tailender: `stumps/attacking` **`+7.4% ± 2.3%`**; next over after `stumps`: `short/attacking` **`+6.4% ± 1.5%`**; AFG 45/5 vs new batter with Jadeja in great touch: `stumps/attacking` **`+1.9% ± 1.2%`**).
  - 2/4 batting departures confirmed (`+1.5% ± 1.2%`, `+1.8% ± 1.3%`); 2/4 batting & 2/2 new_batter exposed linear-$V(s)$ over-blocking bias (`-0.1%` to `-1.6%`), validating Stage-2 full-match confirmation.
- **CLI smoke test (`exit_data.py`, 3 multi-team cups `IND ENG WI`, seeds `2010–2012`, `rank_v=16`, `confirm=120`):**
  - Completed in 64s total (26s `ValueModel` fit with `brier_inn1=0.177`, `brier_inn2=0.0982`; 32s labeling). Produced 8 confirmed search labels (`4 bowling`, `4 batting`, mean confirmed gain `+8.85` pts) with zero errors. Caught and fixed a small-batch mixing edge case so `--search-share` balances in-match search vs in-match anchor independently of pre-match XI/toss rows.

Limitations: Gate 1–3 numbers are CPU simulator diagnostics; no LLM has been trained or evaluated on
the upgraded simulator yet. Prior Modal SFT/GRPO checkpoints were trained on the old simulator and
cannot be directly compared to new-simulator checkpoints without re-evaluating Base and Rules on the
same upgraded simulator.

### Planned next work (not yet run — awaiting Srini's go-ahead & budget)

1. Generate Round-1 multi-team Expert Iteration dataset (`IND ENG WI BAN AFG USA`, holding out `SA`
   and `AUS`) via `exit_data.py` on Modal CPUs, plus a fresh-rollout audit of a 100-row sample of
   `"search"` labels to verify zero inflation.
2. Train Round-1 SFT (`gpt-oss-20b` LoRA on Modal B200) and evaluate Base vs. Rules vs. Round-1 on
   fresh synced World Cups for **both India and held-out South Africa / Australia**.
3. If Round-1 clearly beats Base and approaches/beats Rules, collect Round-2 on-policy trajectories
   from Round-1, re-label with `exit_data.py`, and train Round-2 Expert Iteration.


## 2026-12-11 Overnight run: Multi-team Expert Iteration (Round 1 & Round 2) on upgraded simulator

Authorized budget: $30 on Modal (Srini, 2026-12-11). Estimated total spend across all runs below:
**~$15 / $30** (exact Modal billing to be confirmed on dashboard). Simulator version: `7474f6e53f43f8a8`.

### Pipeline runs and artifacts (Modal Volume `halo-runs`)

1. **Round-1 data generation (`exit_data.py`, 480 cups, 6 teams `IND,ENG,WI,BAN,AFG,USA`, seeds `2000–2479`):**
   - First 64-CPU attempt (`ap-8oKoiFCJvCVyZjCbM5ZwFJ`) was preempted at `336/480` cups; added per-cup
     checkpoint/resume caching (`raw_cups/`) and periodic `volume.commit()` to `exit_data.py`/`modal_exit.py`
     and switched to 32 CPUs (`ap-kwhi1FQsNbQuNyt5UkILVF`), which finished in `2,114 s` (35.2 min).
   - Output `/mnt/halo/exit/round1`: `ValueModel` (`brier_inn1=0.177`, `brier_inn2=0.0982`), `3,809`
     deduplicated train rows (`2,232` confirmed `"search"` rows = `60.0%` of in-match rows, mean
     confirmed gain `+6.31` win-prob pts over anchor on 200 fresh full-match rollouts: `1,357` bowling
     `+6.93%`, `660` batting `+5.26%`, `215` new batter `+5.64%`), and `2,523` disjoint dev rows.
     **South Africa (`SA`) and Australia (`AUS`) were 100% held out from training.**
2. **Round-1 SFT (`cricket-captain-exit-r1`, Modal B200, `ap-XyeBjGtu70GhmgmbdljeyW`):**
   - Base `openai/gpt-oss-20b`, LoRA (`r=64`, `alpha=128`, attention + experts + router), 3 epochs,
     `lr=1e-4`, 321 steps in `684 s` (11.4 min); `train_loss=0.0994`, `eval_loss=0.0728`,
     `eval_mean_token_accuracy=0.9767`. Checkpoint: `/mnt/halo/checkpoints/cricket-captain-exit-r1/checkpoint-321`.
3. **Round-2 on-policy trajectory collection (`ap-nUYoIMyS6xk8PjEgnArHkP`, Modal H100):**
   - `ExIt Round 1` played 120 on-policy cups (`20` per training team across `IND,ENG,WI,BAN,AFG,USA`,
     `seeds 7210–7229`, `T=0.2`) in 12 min → `/mnt/halo/cups/exit-r1-onpolicy`.
4. **Round-2 on-policy relabeling (`ap-jaKwNjSviSGlDnpjMOrmIb`, Modal 32 CPUs):**
   - Replayed all 120 Round-1 cups using **Round-1's own call as `anchor`**, `sample_rate=0.65`,
     `rank_v=24`, `CONFIRM=250` fresh full-match rollouts, retaining up to `3,000` Round-1 rows +
     exact same `2,523` dev rows (`1,079 s`, 18 min).
   - Output `/mnt/halo/exit/round2`: `4,183` train rows (`2,450` confirmed `"search"` rows = `60.0%`
     of in-match rows, mean confirmed gain `+5.99` pts: `1,443` bowling, `760` batting, `247` new batter).
5. **Round-2 SFT (`cricket-captain-exit-r2`, Modal B200, `ap-KC57UKz7brSkzPGPJLuGZs`):**
   - Continued from `cricket-captain-exit-r1/checkpoint-321`, 1.5 epochs, `lr=3e-5`, 177 steps in
     `483 s` (8.0 min); `train_loss=0.0756`. Checkpoint: `/mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177`.

### Results: 200 Synced World Cups (`seeds 6000–6199`, `T=0`) on India & Held-Out South Africa

Modal eval apps: Base (`ap-rbp0LtKTPI8FKhyLfpT0JM`, low reasoning, `T=0`), Round 1 (`ap-NPMEGSciA4HFoqWsPe4fSB`,
direct JSON, `T=0`), Round 2 (`ap-P5pv0xOBdXXi8KdVDL1LoT`, direct JSON, `T=0`). Rules run locally on CPU.
Compact per-cup summaries saved in `results/cups/exit200/*.json`; full traces on Modal Volume `/cups/exit-eval-200/`.

#### India (in-distribution team)

| Captain | Cups won [Wilson 95% CI] | Matches won [Wilson 95% CI] | Invalid |
|---|---|---|---|
| `AI captain (Rules)` | 50/200 (25.0% [20%–31%]) | 558/839 (66.5% [63%–70%]) | 0.0% |
| `Base gpt-oss-20b` (low reasoning) | 50/200 (25.0% [20%–31%]) | 541/843 (64.2% [61%–67%]) | 3.1% |
| `ExIt Round 1` (`checkpoint-321`) | 87/200 (43.5% [37%–50%]) | 673/893 (75.4% [72%–78%]) | 0.0% |
| **`ExIt Round 2` (`checkpoint-177`)** | **91/200 (45.5% [39%–52%])** | **690/909 (75.9% [73%–79%])** | **0.0%** |

Paired per-cup differences (bootstrap 95% CI, n=200):
- `ExIt Round 1 − Base`: cup wins `+0.185 [+0.100, +0.270]`, matches/cup `+0.660 [+0.450, +0.870]`
- `ExIt Round 1 − Rules`: cup wins `+0.185 [+0.105, +0.265]`, matches/cup `+0.575 [+0.360, +0.785]`
- **`ExIt Round 2 − Base`**: cup wins **`+0.205 [+0.115, +0.290]`**, matches/cup **`+0.745 [+0.540, +0.955]`**
- **`ExIt Round 2 − Rules`**: cup wins **`+0.205 [+0.120, +0.290]`**, matches/cup **`+0.660 [+0.445, +0.885]`**
- `ExIt Round 2 − Round 1`: cup wins `+0.020 [-0.060, +0.105]`, matches/cup `+0.085 [-0.110, +0.290]`

#### South Africa (100% held-out unseen team — zero SA training rows)

| Captain | Cups won [Wilson 95% CI] | Matches won [Wilson 95% CI] | Invalid |
|---|---|---|---|
| `AI captain (Rules)` | 30/200 (15.0% [11%–21%]) | 438/781 (56.1% [53%–60%]) | 0.0% |
| `Base gpt-oss-20b` (low reasoning) | 15/200 (7.5% [5%–12%]) | 328/718 (45.7% [42%–49%]) | 7.1% |
| `ExIt Round 1` (`checkpoint-321`) | 54/200 (27.0% [21%–34%]) | 520/830 (62.7% [59%–66%]) | 1.3% |
| **`ExIt Round 2` (`checkpoint-177`)** | **51/200 (25.5% [20%–32%])** | **490/807 (60.7% [57%–64%])** | **0.1%** |

Paired per-cup differences (bootstrap 95% CI, n=200):
- `ExIt Round 1 − Base`: cup wins `+0.195 [+0.130, +0.260]`, matches/cup `+0.960 [+0.760, +1.160]`
- `ExIt Round 1 − Rules`: cup wins `+0.120 [+0.050, +0.190]`, matches/cup `+0.410 [+0.195, +0.630]`
- **`ExIt Round 2 − Base`**: cup wins **`+0.180 [+0.115, +0.245]`**, matches/cup **`+0.810 [+0.610, +1.015]`**
- **`ExIt Round 2 − Rules`**: cup wins **`+0.105 [+0.025, +0.180]`**, matches/cup **`+0.260 [+0.035, +0.490]`**
- `ExIt Round 2 − Round 1`: cup wins `-0.015 [-0.090, +0.060]`, matches/cup `-0.150 [-0.360, +0.065]`

### Key takeaways & limitations
- **Main result:** Cross-fitted multi-team Expert Iteration on the upgraded tactical simulator
  produced a massive, statistically decisive jump over **both** `Base gpt-oss-20b` and the
  hand-written `Rules` captain: **IND `25.0% → 45.5%` cups** (`66.5% → 75.9%` matches, `0.0%` invalid),
  and on **100% unseen South Africa `7.5% (Base) / 15.0% (Rules) → 25.5%–27.0%` cups** (`45.7% / 56.1% → 60.7%–62.7%` matches).
- **Round 1 vs. Round 2:** On IND, Round 2 nudged higher (`43.5% → 45.5%` cups, `75.4% → 75.9%` matches,
  inside 200-cup noise). On unseen SA, Round 2 eliminated nearly all `xi` name-hallucination errors
  (`1.3% → 0.1%` invalid), while staying statistically level with Round 1 on win rate (`25.5%` vs `27.0%`).
- **Remaining caveats / optional next checks (not run yet, ~$15 budget unused):**
  - Fresh-seed sealed evaluation on completely unseen `AUS` (the second held-out team) and/or fresh
    seeds `6200–6299` to separate dev-like selection between Round 1 and Round 2 before finalizing
    the submission checkpoint.
  - Exact Modal billing check on the dashboard; publishing checkpoints/datasets to Hugging Face and
    filling `competition/submission.yaml` await Srini's explicit authorization.


## 2026-12-11 Confirmed-Tier Offline GRPO & 300-Cup Sealed Final Benchmark (`IND`, `SA`, `AUS`)

Authorized by Srini (within the existing $30 Modal budget; estimated incremental spend ~$8.50, cumulative
~$23.50 / $30; exact total to be verified on Modal billing). Simulator version: `7474f6e53f43f8a8`.

### Confirmed-Tier Offline GRPO on top of `ExIt Round 2`

Hypothesis: Earlier offline GRPO attempts failed because rewards were noisy (600-playout best–worst gaps near
their own SE on the flat simulator) and attempt 1 lacked a KL anchor. On top of `ExIt Round 2`, using
strict two-stage paired confirmation (`rl_preferences.confirmed_tiers()`, Stage-1 `n1=200` + independent
Stage-2 `n2=300`, one-sided Bonferroni 95% lower bound > `0.5` win-prob pts, invalid replies ranked `-1`)
with KL-anchored attention-only LoRA (`kl_beta=0.05`, `lr=5e-6`) should eliminate Monte Carlo reward noise
and push down residual invalid/tactical mistakes without policy collapse.

1. **Confirmed-Tier GRPO data (`exit_rl_data.py` + `train/modal_exit_rl.py`, `ap-jjLj9UUeEo76iWmy3Ar5Of`, 27 min):**
   - 120 multi-team training cups (`IND,ENG,WI,BAN,AFG,USA`, `seeds 3200–3319`; `SA` and `AUS` 100% excluded)
     produced `2,908` live moments. Sampled `K=8` replies per moment from `ExIt Round 2` (`checkpoint-177`) at
     `T=0.9` on 1× H100 (6 min), then ran two-stage confirmation on 32 CPUs (`1,175 s`).
   - Finding saved in `results/rl/exit-r2-confirmed/stats.json`: out of `2,908` moments, `2,750` had `≥2`
     distinct legal replies and `2,320` entered Stage 2, yet only **`56` (1.9%)** had a nominal Stage-1 spread
     `≥10` pts and only **`44` (1.5%)** passed strict Stage-2 tactical confirmation (`24` bowling, `11` new
     batter, `9` batting). Another **`70` groups** caught rare invalid/hallucinated replies (e.g., wrong player
     name or `"balance"` instead of `"balanced"`), yielding **`114` zero-noise informative groups**
     (`70` `(-1,0)`, `41` `(0,1)`, `2` `(0,1,2)`, `1` `(-1,0,1)`).
2. **Confirmed-Tier Offline GRPO training (`train/modal_rl_train.py`, `ap-ocVM1x051hQPBQA3YtQ7bi`, Modal B200, 12 min):**
   - Config: `offline-grpo-gptoss-20b-lora-kl.yaml` (`kl_beta=0.05`, `loss_type=dapo`, `advantage_method=quantile_norm`,
     attention-only PEFT LoRA `r=64`, `alpha=128` on `[q_proj, k_proj, v_proj, o_proj]`) anchored to
     `/mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177`, `lr=5e-6`, `grad_accum=4`, `warmup_steps=5`,
     `2.0` epochs (`432` optimizer steps over `108` train / `6` eval groups; `train_runtime=564.2 s`).
   - Training/eval curve: `eval_loss` fell monotonically from `0.05254` (step 27) to **`0.03995`** (step 432);
     `eval_negative/logps_mean` dropped 4× (`-0.1016 → -0.4025`); KL drift remained tiny (`eval_positive/kl_mean=0.00895`,
     `eval_negative/kl_mean=0.01003` at step 432). Pre-committed to **`checkpoint-432`** solely from training/eval
     curves before running any sealed test.

### 100% Sealed Final Benchmark (`seeds 6200–6299`, 100 synced cups per team × 3 teams = 300 cups/captain)

Fresh sealed seeds `6200–6299` never touched during data generation, SFT, RL, or dev selection; `T=0`, synced
dice. Teams: **IND** (in-distribution), **SA** (100% unseen held-out), and **AUS** (100% unseen — never in
train, dev, or prior evals). Modal eval apps: Base (`ap-WW6B8eA37jiwxrbCth0t9o`, low reasoning, 57 min),
`ExIt Round 2` + `ExIt R2 + GRPO` served together in one H100 vLLM container via `--lora`
(`ap-2yQWhKBanHP2NrSpz8SwvF`, 46 min). Local CPU `Rules` baseline (`0.0%` invalid). Zero missing cups across
all 1,200 sealed runs. Compact summaries committed in `results/cups/sealed100/*.json`; full traces on Modal
Volume `/cups/exit-sealed-100/`.

#### Pooled All 3 Teams (300 Sealed World Cups: `IND + SA + AUS`)

| Captain | Sealed Cups Won [Wilson 95% CI] | Sealed Matches Won [Wilson 95% CI] | Avg Invalid |
|---|---|---|---|
| `Base gpt-oss-20b` (low reasoning) | 47/300 (15.7% [12%–20%]) | 704/1200 (58.7% [56%–61%]) | 7.82% |
| `AI captain (Rules)` | 68/300 (22.7% [18%–28%]) | 751/1222 (61.5% [59%–64%]) | 0.00% |
| `ExIt Round 2` (`checkpoint-177`) | 118/300 (39.3% [34%–45%]) | 943/1316 (71.7% [69%–74%]) | 0.05% |
| **`ExIt R2 + Confirmed-Tier GRPO` (`checkpoint-432`)** | **137/300 (45.7% [40%–51%])** | **976/1330 (73.4% [71%–76%])** | **0.02%** |

Pooled paired per-cup differences (bootstrap 95% CI, `n=300`):
- **`ExIt R2 + GRPO − Base`**: cup wins **`+0.300 [+0.237, +0.363]`** (2.9× Base), matches/cup **`+0.907 [+0.730, +1.083]`**
- **`ExIt R2 + GRPO − Rules`**: cup wins **`+0.230 [+0.163, +0.293]`** (2.0× Rules), matches/cup **`+0.750 [+0.573, +0.930]`**
- **`ExIt R2 + GRPO − ExIt Round 2`**: cup wins **`+0.063 [+0.000, +0.127]`** (`+19` cups), matches/cup `+0.110 [-0.047, +0.263]` (`+33` matches; positive on all 3 teams)

#### Pooled 100% Unseen Teams Only (200 Sealed World Cups: `SA + AUS`)

- `Base`: `24/200` (`12.0%`), `53.9%` matches | `Rules`: `37/200` (`18.5%`), `58.2%` matches | `ExIt Round 2`: `68/200` (`34.0%`), `67.7%` matches | **`ExIt R2 + GRPO`: `79/200` (`39.5% [33%–46%]`), `69.4%` matches**
- Paired `ExIt R2 + GRPO − Base`: **`+0.275 [+0.200, +0.350]`** cups (3.3× Base), **`+0.955 [+0.755, +1.155]`** matches/cup
- Paired `ExIt R2 + GRPO − Rules`: **`+0.210 [+0.130, +0.285]`** cups (2.1× Rules), **`+0.695 [+0.485, +0.905]`** matches/cup

#### Per-Team Breakdown (100 Sealed World Cups Each, `seeds 6200–6299`)

| Team | Captain | Cups Won [95% CI] | Matches Won [95% CI] | Invalid | Paired Cup Δ vs Rules / vs Base |
|---|---|---|---|---|---|
| **IND** (seen) | `Rules` | 31/100 (31.0% [23%–41%]) | 287/425 (67.5%) | 0.00% | — |
| **IND** (seen) | `Base` | 23/100 (23.0% [16%–32%]) | 292/436 (67.0%) | 3.44% | — |
| **IND** (seen) | `ExIt Round 2` | 50/100 (50.0% [40%–60%]) | 361/456 (79.2%) | 0.00% | `+19.0%` / `+27.0%` |
| **IND** (seen) | **`ExIt R2 + GRPO`** | **58/100 (58.0% [48%–67%])** | **373/461 (80.9%)** | **0.00%** | **`+27.0% [+15,+39]` / `+35.0% [+22,+47]`** |
| **SA** (unseen) | `Rules` | 18/100 (18.0% [12%–27%]) | 219/385 (56.9%) | 0.00% | — |
| **SA** (unseen) | `Base` | 5/100 (5.0% [2%–11%]) | 159/354 (44.9%) | 7.30% | — |
| **SA** (unseen) | `ExIt Round 2` | 28/100 (28.0% [20%–38%]) | 244/409 (59.7%) | 0.14% | `+10.0%` / `+23.0%` |
| **SA** (unseen) | **`ExIt R2 + GRPO`** | **26/100 (26.0% [18%–35%])** | **248/408 (60.8%)** | **0.06%** | **`+8.0% [-3,+19]` / `+21.0% [+12,+30]`** |
| **AUS** (unseen) | `Rules` | 19/100 (19.0% [12%–28%]) | 245/412 (59.5%) | 0.00% | — |
| **AUS** (unseen) | `Base` | 19/100 (19.0% [12%–28%]) | 253/410 (61.7%) | 12.72% | — |
| **AUS** (unseen) | `ExIt Round 2` | 40/100 (40.0% [31%–50%]) | 338/451 (74.9%) | 0.00% | `+21.0%` / `+21.0%` |
| **AUS** (unseen) | **`ExIt R2 + GRPO`** | **53/100 (53.0% [43%–62%])** | **355/461 (77.0%)** | **0.01%** | **`+34.0% [+23,+45]` / `+34.0% [+22,+45]`** |

### Verdict & Status
- **Verified final model:** **`ExIt R2 + Confirmed-Tier GRPO`** (base `/mnt/halo/checkpoints/cricket-captain-exit-r2/checkpoint-177` + KL-anchored attention LoRA `/mnt/halo/checkpoints/cricket-captain-exit-r2-grpo/checkpoint-432`).
- It wins **45.7%** of all 300 sealed World Cups (nearly **3× Base `15.7%`** and **2× hand-written Rules `22.7%`**), achieves **0.02%** average invalid rate (vs Base `7.82%`), improves match win rate over `ExIt Round 2` on **all three teams** (`IND 79.2% → 80.9%`, `SA 59.7% → 60.8%`, `AUS 74.9% → 77.0%`), cuts unseen-SA invalid rate more than in half (`0.14% → 0.06%`), and achieves a statistically significant `+13.0% [+1.0%, +25.0%]` cup-win lift over `ExIt Round 2` on completely unseen **Australia** (`40% → 53%`).
- **Mechanistic explanation of the GRPO lift (first 15 sealed cups per team):** Base `gpt-oss-20b` almost never sets a `defensive` field (`0.3%–1.0%`) and spams `attack` batting (`51%–63%`). `ExIt Round 2` learned situational field/plan switching, but still over-deployed `attacking` fields (`33%–44%`) and risky `short` plans (`18%–31%`). Confirmed-Tier GRPO learned consistent **tactical restraint** across all three teams — doubling `defensive` field usage on IND (`9.4% → 19.4%`) and unseen AUS (`12.0% → 22.3%`), raising it on unseen SA (`25.6% → 37.0%`), trimming over-used `short` deliveries (`IND 30.9% → 23.0%`, `SA 18.3% → 9.5%`, `AUS 28.5% → 19.9%`), and shifting into `wide`/`mix` plans when batters are set.
- **Draft kept local:** No remote push, Hugging Face model/dataset upload, or competition submission performed; awaiting Srini's explicit authorization to package, publish, and build the writeup/Space.
