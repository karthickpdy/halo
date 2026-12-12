# Social Media Drafts — CrickSim (`gpt-oss-20b` + White Circle Halo)

> **Best posting window:** Saturday Dec 12, **8:00–9:30 AM PT** (US morning + Europe afternoon + India 9:30–11:00 PM IST prime time).
> **Video to attach to Tweet 1 & LinkedIn:** `cricket_captain/results/cricksim_x_15s.mp4` (`1920×1080`, 15s, 0.62 MB).
> **X algorithm tip:** Keep **no external links in Tweet 1** (video + text only) — links live in Tweet 2 and Tweet 6 so X doesn't throttle reach.

---

## X (Twitter) Thread (Use Tweet 1 URL for `finetune.post` in `competition/submission.yaml`)

### Tweet 1 (Attach `cricksim_x_15s.mp4` — NO link in Tweet 1!)
I built **CrickSim** — a live T20 World Cup cricket simulator calibrated from real ball-by-ball match data — then post-trained `openai/gpt-oss-20b` with @WhiteCircleAI Halo to captain a team live (lineup, bowlers, field placements, batting risk every over).

Across **300 held-out T20 World Cups** (identical match luck for every captain):
- Base `gpt-oss-20b`: **15.7%** trophies (47 of 300 · 7.82% invalid calls)
- Trained captain: **45.7%** trophies (**137 of 300** · **0.02%** invalid!)

On **Australia** — a squad it NEVER saw in training: **53 of 100** vs **19 of 100** for Base.

You can play live right in your browser + watch 3D Hawk-Eye replays below 🧵👇

### Tweet 2 (Interactive Space Link + Why the First 4 Runs Failed)
Play CrickSim live in your browser (zero installs, runs our Python engine via WebAssembly) and step through side-by-side 3D replays:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

The real story: our first 4 post-training runs **failed** to beat our hand-coded strategy rules (stuck at 21–25%).

Auditing the match logs caught 3 brutal bugs:
1. A simulator loophole where promoting tailender Jasprit Bumrah up the batting order accidentally gave him star-batter stats.
2. Naive offline GRPO without a KL anchor damaged shared tokens and hallucinated player names (`"Suryak Kumar Yadav"`, 9% invalid).
3. Whole-match self-play across 512 World Cups had only **1.4%** state overlap once matches diverged after Over 1.

### Tweet 3 (AlphaZero-Style Search & Distill)
When you have a fast simulator, you don't need RL to guess moves in the dark — you can **compute** the right call.

We fixed the game's tactics (verified zero fixed-strategy loopholes), trained across 6 World Cup squads while holding out **South Africa & Australia** completely, and ran 2 rounds of cross-fitted **Expert Iteration**:
- Fast value model nominates 1 candidate move
- 200–250 fresh full-match simulations confirm it actually wins more games
- Lifted trophy wins **15.7% → 39.3%** (`0.05%` invalid).

### Tweet 4 (114 Clean RL Groups Beat 2,900 Noisy Ones)
Could RL still improve an already-strong SFT captain?

We sampled 8 candidate calls across 2,908 live moments and ran a strict 2-stage paired confirmation test. 96% were statistical ties — leaving **just 114 zero-noise teaching moments** (44 confirmed tactical errors + 70 hallucination catches).

12 minutes of KL-anchored Offline GRPO (`kl_beta=0.05`, Halo 1.3.0 on one Modal B200) pushed trophy wins **39.3% → 45.7%** — and **40% → 53%** on completely unseen Australia!

### Tweet 5 (What It Actually Learned: Defense & Timing)
Looking inside the match logs showed *why*:
- Base `gpt-oss-20b` sets a defensive field **<1%** of the time and swings recklessly.
- Our 114 clean RL groups taught **tactical restraint** across every squad: doubling defensive fields against settled batters (`9.4% → 19.4%` IND, `12.0% → 22.3%` unseen AUS, `25.6% → 37.0%` unseen SA) and cutting risky short-ball overs.

On identical dice (`IND vs AUS`, seed 6246), Base collapsed to 102 all out; our trained captain paced India to 199/8, aimed Bumrah at the stumps for a `0/2` first over, and won a 3-run last-over thriller.

### Tweet 6 (Open Weights, Dataset & Code)
Everything is open-source, reproducible, and cost **~$23.50** on @modal_labs with @WhiteCircleAI Halo 1.3.0:

- Play Live & 3D Replays: https://huggingface.co/spaces/karthickpdy/cricket-captain-halo
- Merged Model (`bf16`): https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Full Dataset: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data
- Code: https://github.com/karthickpdy/halo/tree/work/cricket_captain

Player ratings calibrated from Cricsheet (ODC-By). Try captaining India vs South Africa right in your browser!

---

## LinkedIn Post (Attach `cricksim_x_15s.mp4`)

**I built CrickSim — a T20 World Cup cricket simulator calibrated from real ball-by-ball data — then post-trained an open-weight 20B LLM (`openai/gpt-oss-20b`) to captain a full World Cup live.**

Even if you've never watched cricket, T20 is a great AI decision-making benchmark: 8 national teams play a knockout tournament where a captain makes ~45 live risk/reward calls per match (starting XI, bowler & field placement every over, per-batter aggression, and next batter after each wicket), all in strict JSON.

Evaluated across **300 held-out T20 World Cups** (identical random luck for every captain, with **South Africa and Australia** held out 100% from training):
- **Base `gpt-oss-20b`:** 15.7% World Cups won (47 of 300 · 7.82% invalid / hallucinated calls)
- **Hand-coded Rules AI:** 22.7% World Cups won (68 of 300)
- **Our Trained Captain (Expert Iteration + Clean-Signal GRPO):** **45.7% World Cups won** (**137 of 300**, 73.4% match wins, **0.02%** invalid)
- **Zero-shot on completely unseen Australia:** **53 of 100** vs **19 of 100** for Base

**Three engineering lessons from the 4 runs that failed before this worked:**
1. **Audit your environment before throwing more GPUs at it.** Our first runs couldn't beat the rules engine because the original simulator had flat tactics — plus a subtle bug where promoting bowler Jasprit Bumrah up the batting order accidentally gave him star-batter stats.
2. **When you have a simulator, search & distill before RL.** Two rounds of AlphaZero-style cross-fitted Expert Iteration (verifying every nominated move on 200–250 fresh full-match simulations across 6 teams) lifted trophy wins from 15.7% → 39.3%.
3. **114 zero-noise RL examples beat 2,900 noisy ones.** Earlier GRPO attempts either broke player names (without KL) or stalled on Monte Carlo noise. By filtering out 96% of statistical ties with two-stage confirmation and running KL-anchored Offline GRPO (White Circle Halo 1.3.0 on one Modal B200, 12 minutes), the model learned consistent **tactical restraint** — doubling defensive field placements against settled batters across seen and unseen teams alike, pushing trophy wins from 39.3% → **45.7%**.

Total Modal compute spend for the final pipeline + 300-World-Cup evaluation: **~$23.50**.

You can **play CrickSim live right in your browser** (zero installs — runs our exact Python simulator in WebAssembly) or step through side-by-side 3D Hawk-Eye match replays on Hugging Face Spaces:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

Open-weight model & datasets on Hugging Face:
- Model: https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Dataset: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data

#MachineLearning #LLM #ReinforcementLearning #GRPO #PostTraining #OpenSourceAI #WhiteCircleHalo #Modal
