# Social Media Drafts — Captain's Call (`gpt-oss-20b` + White Circle Halo)

> Replace `<SPACE_URL>` with the live Hugging Face Space URL (`https://huggingface.co/spaces/karthickpdy/cricket-captain-halo`) once published.
> Tip: Record a 15-second screen capture of the **Watch Replays** tab (`Unseen Australia vs India`, hit **▶ Auto-Play** from Over 1 → 20) to attach to Tweet 1 and the LinkedIn post!

---

## X (Twitter) Thread (Use Tweet 1 URL for `finetune.post` in `competition/submission.yaml`)

### Tweet 1 (Hook + 15s Replay Video / Screenshot)
I built a T20 cricket World Cup strategy game from real match data — then post-trained `openai/gpt-oss-20b` with @WhiteCircleAI Halo to captain a team live (lineup, bowlers, field placements, batting risk every turn).

Tested on **300 brand-new simulated tournaments** (identical luck for every captain):
🏏 Base gpt-oss-20b: **15.7%** trophies (7.8% invalid calls)
🤖 Hand-coded Rules AI: **22.7%** trophies
🔥 Our trained captain: **45.7%** trophies (**0.02%** invalid!)

On **Australia** — a squad it NEVER saw in training: **53% vs 19% Base / 19% Rules.**

Watch replays + try captaining a match yourself: `<SPACE_URL>` 🧵👇

### Tweet 2 (Why the First 4 Runs Failed)
The real lesson: our first 4 training runs **failed** to beat the hand-coded rules (stuck at 21–25%).

Auditing the match logs & simulator caught 3 brutal bugs:
1️⃣ A simulator bug where promoting tailender Jasprit Bumrah up the batting order magically gave him star-batter stats.
2️⃣ Naive offline GRPO without KL anchoring hammered shared tokens and corrupted player names (`"Suryak Kumar Yadav"`, 9% invalid).
3️⃣ Naive self-play across 512 cups had only **1.4%** state overlap once games diverged after turn 1.

### Tweet 3 (AlphaZero-Style Search & Distill)
When you have a fast simulator, you don't need RL to guess moves in the dark — you can **compute** the right call.

We fixed the game's tactics (verified zero fixed-strategy loopholes), trained across 6 World Cup squads while holding out **South Africa & Australia** completely, and ran 2 rounds of cross-fitted **Expert Iteration**:
• Fast value model nominates 1 candidate move
• 200–250 fresh full-match simulations verify it actually wins more games
• Jumped trophy wins **15.7% → 39.3%** (`0.05%` invalid).

### Tweet 4 (114 Clean RL Groups Beat 2,900 Noisy Ones)
Could RL still improve an already-strong model?

We sampled 8 candidate calls across 2,908 moments and ran a strict 2-stage confirmation test. 96% were ties — leaving **just 114 zero-noise teaching moments** (44 clear tactical mistakes + 70 hallucination catches).

12 minutes of KL-anchored Offline GRPO (`kl_beta=0.05`, Halo 1.3.0 on one Modal B200) pushed trophy wins **39.3% → 45.7%** — and **40% → 53%** on completely unseen Australia!

### Tweet 5 (What It Actually Learned: Defense)
Looking inside the match logs showed *why*:
• Base `gpt-oss-20b` sets a defensive field **<1%** of the time and swings recklessly.
• Our 114 clean RL groups taught **tactical restraint** across every team: roughly doubling defensive field placements against settled batters (`9.4% → 19.4%` IND, `12.0% → 22.3%` unseen AUS, `25.6% → 37.0%` unseen SA) and cutting risky short-ball overs.

On the exact same match & luck (unseen AUS vs IND), Base leaked **259/6**; our model choked India to **175/5** and won in the final over.

### Tweet 6 (Links)
Everything is open-source, reproducible, and cost **~$23.50** on @modal_labs with @WhiteCircleAI Halo 1.3.0:

🌐 Interactive Writeup, Replays & Playable Game: `<SPACE_URL>`
🤗 Merged Model: `https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo`
📊 Full Dataset: `https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data`
💻 Code: `https://github.com/karthickpdy/halo/tree/work/cricket_captain`

Built with Cricsheet data (ODC-By). Play a 2-minute World Cup Final right in your browser!

---

## LinkedIn Post

**I built a T20 cricket World Cup strategy simulator from real match data — then post-trained an open-weight 20B LLM (`openai/gpt-oss-20b`) to out-captain both its base model and a hand-coded rules engine.**

Even if you've never watched cricket, T20 is a great AI testbed: 8 national teams play a knockout tournament where a captain makes ~45 live risk/reward decisions per match (lineup selection, bowler & field placement every turn, per-batter risk level, and substitutions after outs), all in strict JSON.

Tested on **300 brand-new simulated tournaments** (identical random luck across every captain, with **South Africa and Australia** held out 100% from training):
• **Base `gpt-oss-20b`:** 15.7% World Cup wins (7.82% invalid / hallucinated calls)
• **Hand-coded Rules AI:** 22.7% World Cup wins
• **Our Trained Captain (Expert Iteration + Clean-Signal GRPO):** **45.7% World Cup wins** (73.4% match wins, **0.02%** invalid)
• **Zero-shot on completely unseen Australia:** **53.0% vs 19.0% Base & 19.0% Rules AI**

**Three engineering lessons from the 4 runs that failed before this worked:**
1. **Audit your environment before throwing more GPUs at it.** Our first runs couldn't beat the rules engine because the original simulator had flat tactics — plus a subtle bug where promoting bowler Jasprit Bumrah up the batting order accidentally gave him star-batter stats.
2. **When you have a simulator, search & distill before RL.** Two rounds of AlphaZero-style cross-fitted Expert Iteration (verifying every nominated move on 200–250 fresh full-match simulations across 6 teams) jumped trophy wins from 15.7% → 39.3%.
3. **114 zero-noise RL examples beat 2,900 noisy ones.** Earlier GRPO attempts either broke player names (without KL) or stalled on Monte Carlo noise. By filtering out 96% of statistical ties with two-stage confirmation and running KL-anchored Offline GRPO (White Circle Halo 1.3.0 on one Modal B200, 12 minutes), the model learned consistent **tactical restraint** — doubling defensive field placements against settled batters across seen and unseen teams alike, pushing trophy wins from 39.3% → **45.7%**.

Total Modal compute spend for the final pipeline + 300-tournament evaluation: **~$23.50**.

You can read the full plain-English story, step over-by-over through head-to-head replays on identical match luck, or play a 2-minute match yourself in the interactive Hugging Face Space:
👉 `<SPACE_URL>`

Open-weight model & datasets on Hugging Face:
• Model: `karthickpdy/cricket-captain-gptoss-20b-exit-grpo`
• Dataset: `karthickpdy/cricket-captain-exit-grpo-data`

#MachineLearning #LLM #ReinforcementLearning #GRPO #PostTraining #OpenSourceAI #WhiteCircleHalo #Modal
