# Results: how good are language models as T20 captains before training?

Written for the panel. Every number here comes from the run folders in `results/` and can be
regenerated with the commands at the end. Planned work is labelled as planned.

## The task

A model captains India through the 2024 T20 World Cup from the Super 8 (three group matches,
a semi-final and the final, at the real grounds against the real squads), in a simulator fitted
to Cricsheet ball-by-ball data. It makes every captain's call from the same information a
person sees in the web game, replying in JSON:

| Decision | When | Choices |
|---|---|---|
| XI and batting order | before each match | 11 of 15 (keeper, at least 5 bowlers) |
| Toss | when India win it | bat or bowl |
| Bowler, plan, field | start of every over | legal bowlers x 4 plans x 3 fields, with projected runs and wicket chance for each |
| Batting aggression | every over, per batter | block, rotate, balanced, attack, hit out, with projections |
| Next batter | after each wicket | who goes in and how they start |

About 45 decisions a match, 150 to 200 a cup. Every other side is captained by the AI captain:
hand-written rules (best projected bowler, balanced batting that adapts to the chase), which is
also the reference a trained model must beat.

## How the simulator was made fair before measuring

- Player ratings use only matches before the Super 8; the scoring level comes from recent
  T20Is in the Caribbean. Simulated first innings average 162 against 164 in the real Super 8
  and knockouts.
- Opponents field the XI they really played (Cricsheet).
- Tactics were re-tuned so that no option wins everywhere: each non-default plan, field and
  batting level is a fair trade of runs for wickets in the middle overs (8 runs a wicket).
  Before this, "attack the stumps", the attacking field and attacking batting each beat the
  default in every phase, a loophole a trained model would have exploited.
- Evaluation uses synced dice: each delivery's luck depends only on its place in the match, so
  two captains on the same seed meet the same luck ball for ball.

## Before training: six models and two references on the same three World Cups

Same 3 World Cups for every captain (seeds 1000-1002, synced dice).

| Captain | Thinking | Cups won | How far India got | India matches won (95% CI) | Invalid replies | Batting attack / defend | Attacking fields | Non-default plans | Cost |
|---|---|---|---|---|---|---|---|---|---|
| AI captain (hand-written rules) | - | 1/3 | 1 semi-final, 1 final, 1 champions | 9/14 (64%, 39%-84%) | 0.0% | 9% / 20% | 6% | 0% | - |
| Random legal answers | - | 0/3 | 2 super 8, 1 semi-final | 5/10 (50%, 24%-76%) | 0.0% | 43% / 40% | 28% | 80% | - |
| gpt-oss-20b | low | 0/3 | 2 super 8, 1 final | 5/11 (45%, 21%-72%) | 6.0% | 57% / 3% | 25% | 27% | $0.020 |
| gpt-oss-120b | low | 1/3 | 1 semi-final, 1 final, 1 champions | 11/14 (79%, 52%-92%) | 0.3% | 38% / 16% | 46% | 20% | $0.070 |
| Gemma 4 26B-A4B | off | 1/3 | 1 super 8, 1 semi-final, 1 champions | 9/12 (75%, 47%-91%) | 0.9% | 68% / 9% | 86% | 75% | $0.043 |
| Qwen3.5-9B | off | 0/3 | 2 super 8, 1 semi-final | 3/10 (30%, 11%-60%) | 2.8% | 56% / 12% | 86% | 80% | $0.034 |
| Inkling-2-Small | low | 1/3 | 2 semi-final, 1 champions | 9/13 (69%, 42%-87%) | 0.0% | 37% / 30% | 34% | 69% | $0.228 |
| GPT-5.6 Luna (reference, not trainable) | low | 1/3 | 1 semi-final, 1 final, 1 champions | 10/14 (71%, 45%-88%) | 3.1% | 34% / 46% | 47% | 91% | $0.225 |

Batting attack / defend: share of batting calls at attack or hit out / at block or rotate.
Attacking fields and non-default plans: share of overs. Cost at OpenRouter list prices on
2026-12-09. "Thinking off": Gemma and Qwen think for about 2,000 tokens a call when allowed
(20+ seconds), so they ran without thinking; the others ran with low reasoning effort.

Per model:
- gpt-oss-20b: 486 decisions, 378,899 prompt and 65,348 completion tokens; invalid: bowling: bad plan or field: 'balanced', 'balanced' (x9); new_batter: batter 'Hardik Pandya' is not waiting to bat (x2); batting: no valid level for YBK Jaiswal (x2); batting: aggression must be an object of batter: level (x2)
- gpt-oss-120b: 594 decisions, 501,049 prompt and 68,189 completion tokens; invalid: batting: no valid level for Kuldeep Yadav (x1); xi: Pick a wicketkeeper (x1)
- Gemma 4 26B-A4B: 532 decisions, 423,676 prompt and 19,815 completion tokens; invalid: bowling: bad plan or field: 'attacking', 'attacking' (x2); xi: unknown player 'Ravichandran Ashwin' (x1); xi: A player is picked twice (x1); new_batter: batter 'Ravi Bishnoi' is not waiting to bat (x1)
- Qwen3.5-9B: 472 decisions, 381,896 prompt and 15,939 completion tokens; invalid: xi: Pick a wicketkeeper (x4); batting: no valid level for SA Yadav (x2); new_batter: batter 'Rohit Sharma' is not waiting to bat (x1); new_batter: batter 'Rishabh Pant' is not waiting to bat (x1)
- Inkling-2-Small: 572 decisions, 499,888 prompt and 306,301 completion tokens; invalid: none
- GPT-5.6 Luna (reference, not trainable): 587 decisions, 458,259 prompt and 110,778 completion tokens; invalid: new_batter: batter 'Shiv Dube' is not waiting to bat (x10); batting: no valid level for S Dube (x6); bowling: bowler 'Shiv Dube' is not one of the options (x2)


### What this shows

1. **Three cups cannot rank captains on results.** Random legal answers won 5 of 10 matches
   here; every interval spans roughly 20% to 90%. Over 60 cups on the same footing, the AI
   captain won 22% of cups (67% of matches) and random answers 0% (48% of matches): the game
   rewards good captaincy, but it takes many matches to see it. Results-based comparison needs
   many more cups (planned, below).
2. **Reliability differs a lot.** Invalid replies: Inkling-2-Small 0%, gpt-oss-120b 0.3%,
   Gemma 0.9%, Qwen3.5-9B 2.8%, GPT-5.6 Luna 3.1% (it invented the name "Shiv Dube"),
   gpt-oss-20b 6.0% (mostly a field value written as the plan). Qwen picked XIs without a
   wicketkeeper four times in nine.
3. **Every model plays more aggressively than the rules, and most without regard to the
   situation.** The AI captain attacks in 9% of batting calls and almost never changes plan
   or field; the models attack in 34% to 68%. Gemma and Qwen set attacking fields in 86% of
   overs and non-default plans in 75% to 80%, about as often as random answers (28%, 80%),
   which suggests the choices are not tied to the state of the game. Since the tactics are now
   fair trades, indiscriminate aggression does not pay on average.
4. **Bigger is not reliably better here.** gpt-oss-120b and Gemma did best on results; the
   reference GPT-5.6 Luna did not clearly beat them, at three to five times the cost.

## How every match is recorded, attributed, checked and replayed

Every run is a folder in `results/baseline/<run>/` (layout and fields in
[results/README.md](../results/README.md)):

- `manifest.json`: who captained (model id, endpoint, temperature, max tokens, reasoning
  setting), the opponents, seeds, code commit, a hash of the simulator's source, usage, cost
  and the headline metrics.
- `decisions.jsonl.gz`: every decision with its run, captain, match id and position (innings,
  over, ball, score, target), the exact prompt, the raw reply, the parsed call, validity, the
  fallback if any, and (for runs from now on) the API call's id and token counts.
- `matches.jsonl.gz`: all 15 matches of every cup, AI v AI included, each with both captains,
  XIs, toss, scorecards, fall of wickets, runs per over and every delivery with commentary.
- `cups.jsonl`: final group tables, every result and the champion.

A match is fully determined by its cup seed and the replies, so a run can be rebuilt without
the model: `ReplayPolicy` feeds the replies back and checks that every prompt equals the
recorded one. All eight runs (six models, two references) replay exactly and were re-exported
into this format that way; a changed reply makes the replay stop (tested), and scorecards are
checked to add up in every match (tested). The same replay gives the exact state at any
decision, which is what the training reward needs. Matches played in the web game are saved
the same way, attributed to "person (web game)".

## Decision quality: the low-noise measure (done 2026-12-09)

Match results over three cups are mostly luck. Decision quality removes most of it: every
recorded in-match call (bowler, plan and field; batting aggression; next batter) is rebuilt by
replay and compared, on the same luck, with alternatives: every legal bowler with the chosen
plan and field and each plan and field for the chosen bowler; each level for each batter with
the partner held; each waiting batter and each starting level. Candidates are ranked on 40
synced rollouts each; then the actual call, the AI captain's call at that moment and the best
candidate are re-measured on 150 fresh synced rollouts, so the best is not flattered by noise.
The rest of each rollout is played by the AI captain for both sides: the value of a call is
"this call, then sensible captaincy". An unusable reply is scored as the fallback that was
actually played. Calls in settled positions (win chance under 2% or over 98% for every
candidate) are left out. XI and toss decisions are not measured this way (under 2% of calls).

All numbers are points of win chance (1 point = 1%), mean ± standard error over calls.
"Given away" is against the best candidate found; "v AI captain" is the paired difference
between the call made and the AI captain's call in the same position (positive = better than
the rules). "Per match" sums the per-call differences over India's matches and is indicative.

| Captain | Live decisions | Win chance given away per call | Per call v AI captain | Per match v AI captain | Bowling v AI | Batting v AI | New batter v AI | Same call as AI captain |
|---|---|---|---|---|---|---|---|---|
| AI captain (rules) | 498 | 0.31 ± 0.12 | +0.00 ± 0.00 | +0.0 | +0.00 ± 0.00 | +0.00 ± 0.00 | +0.00 ± 0.00 | 100% |
| Random legal answers | 381 | 0.60 ± 0.16 | -0.43 ± 0.17 | -16.3 | -0.28 ± 0.23 | -0.04 ± 0.25 | -2.36 ± 0.65 | 2% |
| gpt-oss-20b | 417 | 0.56 ± 0.14 | -0.24 ± 0.13 | -8.9 | -0.12 ± 0.17 | -0.32 ± 0.20 | -0.38 ± 0.43 | 29% |
| gpt-oss-120b | 445 | 0.17 ± 0.12 | +0.03 ± 0.10 | +1.0 | +0.12 ± 0.13 | -0.06 ± 0.14 | -0.14 ± 0.38 | 33% |
| Gemma 4 26B-A4B | 438 | 0.42 ± 0.14 | +0.10 ± 0.12 | +3.6 | +0.05 ± 0.19 | +0.07 ± 0.22 | +0.32 ± 0.18 | 14% |
| Qwen3.5-9B | 395 | 0.65 ± 0.14 | -0.23 ± 0.14 | -9.1 | -0.29 ± 0.21 | -0.07 ± 0.22 | -0.44 ± 0.26 | 7% |
| Inkling-2-Small | 492 | 0.26 ± 0.12 | +0.17 ± 0.10 | +6.4 | +0.11 ± 0.14 | +0.30 ± 0.17 | -0.02 ± 0.23 | 13% |
| GPT-5.6 Luna (reference) | 426 | 0.25 ± 0.12 | +0.14 ± 0.11 | +4.2 | +0.28 ± 0.14 | -0.10 ± 0.18 | +0.21 ± 0.31 | 10% |

### What this shows

1. **The measure works.** Random answers give away 0.60 points a call and lose 0.43 a call
   to the AI captain, about 16 points of win chance a match; picking a random next batter
   alone costs 2.4 points a call.
2. **gpt-oss-20b and Qwen3.5-9B start clearly below the hand-written rules**: about 0.24
   points worse per call, roughly 9 points of win chance a match, half way from the rules to
   random answers. gpt-oss-20b loses most on batting aggression (-0.32 a call) and on choosing
   the next batter.
3. **gpt-oss-120b, Gemma 4, Inkling-2-Small and GPT-5.6 Luna are level with the rules or a
   little better** (+0.03 to +0.17 a call); none is clearly better on its own (each within
   about two standard errors). Inkling is best on batting (+0.30 a call), Luna on bowling
   (+0.28).
4. **There is room above the rules.** Even the AI captain gives away 0.31 points a call
   against the best one-step alternative (about 11 points a match): the target for training is
   above the rules, not just up to them.
5. **The models rarely agree with the rules** (7% to 33% of calls), so the ones that match
   the rules on value do it with different calls, not by imitation.

### What this means for training

gpt-oss-20b has the clearest story: it starts measurably below the hand-written rules (about
9 points of win chance a match), its errors are diagnosed (indiscriminate aggression, the
next-batter choice, 6% invalid replies), and the same paired comparison gives a reliable
reward. Success is measured on this table: moving from -0.24 a call to above zero, and towards
the 0.31-point headroom the rules leave.

Data: `results/decision_quality/<captain>_decisions.jsonl.gz` (every judged call, linked to its run and match: position,
call made, AI captain's call, best candidate, values, paired differences and their standard
errors) and `<captain>_summary.json`. Regenerate: `python3 -m cricket_captain.decision_quality`
(about 30 minutes on 8 cores; no model calls).

## After SFT (done 2026-12-10)

gpt-oss-20b fine-tuned with LoRA on 8,002 labelled moments (Halo SFT on one Modal B200, 15 minutes
of training; dev loss 0.0554 -> 0.0495, no overfitting). Scored with the eval command on 838
held-out moments (seeds 5000-5039, no prompt shared with training), three seeds, served by vLLM
on Modal: the base model in its own mode (harmony template, low reasoning), the SFT model with its
training template (direct answer). Points of win chance per decision over the AI captain's call
at the same moment, mean of the three seeds per moment, ± standard error over moments:

| | Base gpt-oss-20b | SFT gpt-oss-20b | SFT - base (paired, same dice) |
|---|---|---|---|
| All 838 moments | -0.086 ± 0.043 | -0.048 ± 0.039 | +0.038 ± 0.051 |
| Bowling (370) | -0.091 ± 0.072 | -0.075 ± 0.048 | +0.015 ± 0.080 |
| Batting (360) | -0.062 ± 0.059 | -0.029 ± 0.070 | +0.033 ± 0.078 |
| New batter (108) | -0.150 ± 0.119 | -0.020 ± 0.104 | +0.130 ± 0.116 |
| Invalid replies | 4.8% | 0.5% | |
| Same call as the AI captain | 25% | 73% | |

References on the same moments: AI captain +0.000, random legal answers -0.231 ± 0.091.

Per seed (838 moments each): base -0.122, -0.092, -0.045; SFT +0.015, -0.106, -0.054.

What SFT did: it fixed reliability (invalid replies 4.8% -> 0.5%) and moved the model to the rules
captain's style (73% of calls the same). Its win-chance gain over the base model, +0.04 points a
decision, is within the noise and is not claimed. When the SFT model departs from the AI captain
(27% of its calls) the departures cost 0.18 ± 0.12 points on average: it has not learned the 17% of
labels where the search found better calls. Sampling at temperature 1 may add to this.

Data: `results/eval/moments.jsonl` (the eval set), `results/eval/scores/` (every scored moment for
both models and seeds, and the references).

### Deterministic replies (temperature 0)

The eval above samples at temperature 1, so each seed also resamples the model's choices. With
temperature 0 (each model's most likely call; seeds then differ only in the playout dice):

| | Base gpt-oss-20b | SFT gpt-oss-20b | SFT - base (paired, same dice) |
|---|---|---|---|
| All 838 moments | -0.065 ± 0.053 | +0.026 ± 0.030 | +0.091 ± 0.048 |
| Bowling (370) | -0.058 ± 0.080 | +0.013 ± 0.019 | +0.071 ± 0.082 |
| Batting (360) | -0.016 ± 0.083 | +0.055 ± 0.065 | +0.071 ± 0.060 |
| New batter (108) | -0.255 ± 0.126 | -0.025 ± 0.050 | +0.229 ± 0.136 |
| Invalid replies | 5.8% | 0.0% | |
| Same call as the AI captain | 24% | 92% | |

Per seed: base -0.054, -0.048, -0.094; SFT +0.033, -0.007, +0.051.

Deterministic SFT is level with or slightly above the rules captain, and +0.09 points a decision
above the base model (about 1.9 standard errors: suggestive, not yet firm). Its 69 departures
from the AI captain per seed now gain +0.31 ± 0.23 points on average (at temperature 1 its
departures lost 0.18): it did learn some of the search's better calls, and sampling hid them.
Temperature 0 is the eval command's default from here on: less noise, and each model's own best
call.

### Offline GRPO, first attempt (done 2026-12-10): a negative result

From the SFT model: 8 calls sampled per moment on 1,494 RL moments (seeds 3000-3059), each
rewarded with the win chance it gains over the AI captain's call (600 synced playouts per call);
Halo offline GRPO, LoRA on attention and experts, learning rate 2e-5, no KL, 534 steps (59 min on a
B200). Eval, temperature 0, three seeds:

| | Base | SFT | GRPO |
|---|---|---|---|
| Points per decision over the AI captain | -0.065 ± 0.053 | +0.026 ± 0.030 | +0.022 ± 0.048 |
| Invalid replies | 5.8% | 0.0% | 9.0% |
| Same call as the AI captain | 24% | 92% | 68% |
| Departures per seed, mean gain | 638, -0.09 | 69, +0.31 | 272, +0.07 |

GRPO - SFT: -0.004 ± 0.043. The run made the model depart from the rules more often, for little
gain, and damaged its writing: corrupted player names ("Jas" for Jasprit Bumrah, "Suryak Kumar
Yadav"), repetition loops and broken JSON. The sampled calls in a group share almost every token
and differ mainly in player names, so pushing down a below-average call pushed down the tokens that
spell that player's name; with no KL anchor and a high learning rate, the model unlearned some
names. Next attempt: KL to the SFT model, a lower learning rate, attention-only LoRA, and
checkpoints every 100 steps.

### Offline GRPO, second attempt (done 2026-12-10): format fixed, no gain

Same data, with a KL anchor to the SFT model (0.05), LoRA on attention only (so the anchor is the SFT
model itself), learning rate 5e-6, 534 steps. Invalid replies stayed at 0%, but the policy barely moved
(KL to SFT on good replies 0.016 at the end) and it plays level with SFT over 300 World Cups (below).

## Results over 300 World Cups (done 2026-12-10)

Per-decision scores measure calls; the question that matters is whether a captain wins more. Every captain
below captained India through the same 300 World Cups (seeds 6000-6299) on synced dice, so each met the same
luck ball for ball; replies at temperature 0; the other sides captained by the AI captain.

| Captain | Cups won (95% CI) | India matches won (95% CI) | Invalid replies |
|---|---|---|---|
| gpt-oss-20b base (low reasoning) | 34/300, 11.3% (8%-15%) | 665/1187, 56.0% (53%-59%) | 2.7% |
| **SFT gpt-oss-20b** | **67/300, 22.3% (18%-27%)** | **795/1243, 64.0% (61%-67%)** | **0.0%** |
| GRPO, second attempt | 63/300, 21.0% (17%-26%) | 804/1247, 64.5% (62%-67%) | 0.0% |
| Self-play, round 1 | 66/300, 22.0% (18%-27%) | 792/1246, 63.6% (61%-66%) | 0.0% |
| Search-focused SFT | 75/300, 25.0% (20%-30%) | 829/1264, 65.6% (63%-68%) | 0.0% |
| AI captain (hand-written rules) | 73/300, 24.3% (20%-30%) | 803/1251, 64.2% (62%-67%) | 0.0% |

Paired cup by cup (mean difference per cup, bootstrap 95% interval):

| | Cup wins | India matches won |
|---|---|---|
| SFT - base | +0.110 (+0.053, +0.170) | +0.433 (+0.250, +0.620) |
| GRPO second attempt - SFT | -0.013 (-0.053, +0.027) | +0.030 (-0.073, +0.127) |
| Self-play round 1 - SFT | -0.003 (-0.047, +0.040) | -0.010 (-0.113, +0.090) |
| Search-focused SFT - SFT | +0.027 (-0.020, +0.073) | +0.113 (-0.007, +0.237) |
| Search-focused SFT - AI captain | +0.007 (-0.050, +0.060) | +0.087 (-0.047, +0.220) |
| AI captain - SFT | +0.020 (-0.027, +0.067) | +0.027 (-0.097, +0.157) |

### What this shows

1. **SFT doubles the base model's cup-win rate** (11% to 22%) and wins 8 more matches in 100; both are
   well outside noise. It also removes invalid replies entirely. This is the trained model.
2. **SFT plays at the level of the hand-written rules**, not above them.
3. **Neither method beyond SFT moved it.** Per-call GRPO optimizes one call with the rules captain playing
   the rest, from SFT's own samples; anchored, it stayed next to SFT. Self-play learned from whole-match
   results, but its credit assignment failed (below).

## Self-play, round 1 (done 2026-12-10): why it did not help

Reward-filtered self-training (as in ReST/RAFT): SFT played 64 fresh World Cups 8 times each at temperature
1 on synced dice (2,065 India match plays). For each match, a play's advantage is its result minus the mean
of the plays; each distinct (position, reply) was credited with the summed advantage of the plays that made
it; 7,421 calls with credit above 0.4, plus 2,000 SFT rows, trained the SFT model for one epoch.

67% of matches split (some plays won, some lost), so outcomes did vary. But only 864 of 59,689 positions
(1.4%) were ever met by more than one play with different replies: once plays diverge, every later
position is unique. Nearly all the credit was a whole match's result spread over positions never compared
with an alternative, and match results carry much reshuffled luck, so the round amounted to imitating the
model's own samples. Fixing it needs branching: replay a position with different calls and let the model
itself play on from each, or environmental GRPO with a learned baseline. Both cost many more model calls
per decision; they are the next step, not done here.

## Search-focused SFT (done 2026-12-10)

SFT copied labels that were 82.5% the AI captain's own call. This pass trains the SFT model further on a
mix where calls the search confirmed better than the rules are 40% of rows: 400 more labelled cups on fresh
training seeds (2150-2549) plus the original data, one example per prompt, eval and dev prompts removed;
5,028 search labels (mean +5.0 points over the rules call) and 7,542 standard calls; 2 epochs at 5e-5.

Over the 300 cups it is the best captain on both measures (25.0% cups, 65.6% matches), but no interval
excludes zero: against SFT +0.113 matches per cup (-0.007, +0.237). The per-decision eval does not show the
expected mechanism: it departs from the rules less often than SFT (46 v 69 calls per seed on 838 moments),
and its per-decision score is level with SFT (-0.010 ± 0.013). So the cup gain is not confirmed; a second
300-cup set on fresh seeds is the next check.

Data: `results/cups/cups300/<captain>.json` (every cup), compared with
`python3 -m cricket_captain.cup_compare cricket_captain/results/cups/cups300 --ref gpt-oss-20b-sft`;
`results/selfplay/round1/stats.json`. Every decision and match of every cup is on the Modal Volume.

## Reproduce

```bash
python3 -m cricket_captain.baseline_report                    # the results table, from results/baseline
python3 -m cricket_captain.decision_quality                   # the decision-quality table (about 30 min, 8 cores)
python3 -m cricket_captain.llm_captain --replay cricket_captain/results/baseline/oss20b/decisions.jsonl.gz --cups 3 --seed 1000
python3 -m cricket_captain.llm_captain --policy chat --model openai/gpt-oss-20b --cups 3 --seed 1000 \
    --env-file .env --confirm-spend                             # a new run folder in runs/ (paid API calls)
python3 -m cricket_captain.llm_captain --policy rules --cups 300 --seed 6000 --win-chance 0   # AI captain, 300 cups
python3 -m cricket_captain.cup_compare cricket_captain/results/cups/cups300 --ref gpt-oss-20b-sft
# a model captain over the same 300 cups on Modal (vLLM on one H100), results on the Volume under cups/<tag>/
modal run --detach cricket_captain/train/modal_eval.py::cups_spawn --model <checkpoint> --name <name> \
    --seed 6000 --n-cups 300 --workers 32 --tag cups300
```
