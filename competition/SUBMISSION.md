# Submission

## Track

- Track: ft-gpt-oss
- Model: openai/gpt-oss-20b
- Category (optimization tracks): n/a
- Reference row (optimization tracks): n/a
- Best-use tracks: modal, openrouter
- Team lead: @karthickpdy
- Branch of the public fork that holds the final code: work

## What changed and why

We built **CrickSim** — a Cricsheet-calibrated T20 World Cup cricket simulator — and post-trained `openai/gpt-oss-20b` with White Circle Halo 1.3.0 to captain a team across five live JSON decision types (Playing XI, toss, bowler/plan/field, per-batter batting aggression, and next batter after a wicket). Auditing four unsuccessful earlier runs exposed a tailender-promotion simulator bug, flat 8-runs/wicket tactics, no-KL GRPO name corruption, and Monte Carlo reward noise. We upgraded the simulator to realistic default-neutral situational counterplay (zero fixed-tactic loopholes), ran two rounds of cross-fitted multi-team Expert Iteration across 6 squads while holding out South Africa and Australia 100% unseen, and finished with KL-anchored Confirmed-Tier Offline GRPO on 114 zero-noise Bonferroni-confirmed preference groups. Confirmed-Tier GRPO taught consistent tactical restraint across all teams (doubling defensive field usage against set batters and trimming risky short balls), pushing held-out World Cup win rate nearly 3× above the base model and 2× above the hand-written tactical engine.

Interactive Space (live in-browser play via WebAssembly, 3D Hawk-Eye replays, full writeup): https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

## Result

Measured on **300 held-out synced T20 World Cups** (`seeds 6200–6299`, 100 cups each for seen `IND`, unseen `SA`, and completely unseen `AUS`; `T=0`, simulator `7474f6e53f43f8a8`; Halo 1.3.0 trained on 1× Modal B200, evaluated on 1× Modal H100):

- **Headline (Pooled 300 World Cups):** **15.7%** (Base `openai/gpt-oss-20b`, 47/300) → **45.7%** (`Expert Iteration R2 + Confirmed-Tier GRPO`, 137/300), paired `+30.0% [+23.7%, +36.3%]` (2.9× Base; 2.0× hand-written Rules at `22.7%`).
- **Unseen teams only (`SA + AUS`, 200 World Cups):** `12.0%` Base → `39.5%` Ours (paired `+27.5% [+20.0%, +35.0%]`; Rules `18.5%`).
- **India (seen, 100 World Cups):** `23.0%` Base → `58.0%` Ours (`80.9%` matches, `0.00%` invalid; Rules `31.0%`).
- **Australia (100% unseen, 100 World Cups):** `19.0%` Base → `53.0%` Ours (`77.0%` matches, `0.01%` invalid; Rules `19.0%`; `+13.0% [+1.0%, +25.0%]` over Expert Iteration R2 SFT).
- **South Africa (100% unseen, 100 World Cups):** `5.0%` Base → `26.0%` Ours (`60.8%` matches, `0.06%` invalid; Rules `18.0%`).
- **Pooled match win rate:** `58.7%` Base → `73.4%` Ours (`+0.907` matches/cup).
- **Average invalid JSON / hallucination rate (lower is better):** `7.82%` Base → `0.02%` Ours.

## How to reproduce

```bash
python3 -m cricket_captain.eval_sealed --model karthickpdy/cricket-captain-gptoss-20b-exit-grpo --base-url http://localhost:8000/v1 --seed 6200 --cups 100 --humans IND,SA,AUS
```

Training (1× B200, ~31 min total across ExIt R1 SFT 11.4 min + ExIt R2 SFT 8.0 min + Confirmed-Tier GRPO 12 min; see `cricket_captain/train/modal_sft.py` and `modal_rl_train.py`). Evaluation runs against a single H100 vLLM server (~25–30 min for 300 cups).

## What it builds on

- Ball-by-ball cricket data from [Cricsheet](https://cricsheet.org) (Open Data Commons Attribution License, ODC-By).
- Base model: [`openai/gpt-oss-20b`](https://huggingface.co/openai/gpt-oss-20b) (Apache-2.0).
- Training framework: [White Circle Halo 1.3.0](https://github.com/whitecircle/halo).

## Limits

Performance is measured in a Cricsheet-calibrated simulator against the hand-written Rules captain rather than human international captains or adversarial self-play opponents. On unseen South Africa (100 sealed cups), GRPO improved match win rate (`59.7% → 60.8%`) and halved invalid replies (`0.14% → 0.06%`), while cup wins varied by `-2%` (`28% → 26%`, inside 100-cup noise). Online multi-turn environmental GRPO remains future work.

## Acknowledgment

- Rules read and accepted by: @karthickpdy, 2026-12-06
