# Social Media Drafts — Captain's Call (`gpt-oss-20b` + White Circle Halo)

> Replace `<SPACE_URL>` with the live Hugging Face Space URL (`https://huggingface.co/spaces/karthickpdy/cricket-captain-halo`) once published.
> Record a 15-second screen capture of the **Same Match, Same Luck** tab (`Unseen Australia vs India — Sealed Seed 6229`, hit **▶ Auto-Play** from Over 1 → 20) to attach to Tweet 1 and the LinkedIn post!

---

## X (Twitter) Thread (Use Tweet 1 URL for `finetune.post` in `competition/submission.yaml`)

### Tweet 1 (Hook + 15s Auto-Play Replay Video / Hero Screenshot)
I post-trained `openai/gpt-oss-20b` with @WhiteCircleAI Halo to captain a T20 World Cup cricket team — picking XIs, bowling plans, fields, and batting aggression every over.

On 300 **sealed** World Cups:
🏏 Base gpt-oss-20b: **15.7%** cups (7.8% invalid JSON)
🤖 Hand-written rules engine: **22.7%** cups
🔥 Ours (ExIt + Confirmed-Tier GRPO): **45.7%** cups (**0.02%** invalid!)

On **100% unseen Australia** (never in train/dev): **53% vs 19% Base / 19% Rules.**

Interactive replays + live playable game: `<SPACE_URL>` 🧵👇

### Tweet 2 (The Plot Twist — 4 Failed Runs Before the Breakthrough)
The fun part: our first 4 post-training runs **failed** to beat the hand-coded rules (stuck at 21–25%).

Instead of throwing more GPUs at it, we audited the transcripts and simulator physics — and found 3 brutal bugs:
1️⃣ Promoting tailender Jasprit Bumrah to #5 magically gave him #5 international batting stats (SR 87.9!).
2️⃣ Naive no-KL Offline GRPO hammered player-name tokens (`"Suryak Kumar Yadav"`, 9% invalid).
3️⃣ Naive ReST self-play over 512 cups had only **1.4%** state overlap once matches diverged after over 1.

### Tweet 3 (AlphaZero-Style Expert Iteration Beats Guessing)
When you have a fast simulator, you don't need RL to guess moves from scratch. You can **compute** the right move.

We upgraded the T20 mechanics (situational field/plan counterplay, zero fixed-tactic loopholes) and ran **2 rounds of cross-fitted multi-team Expert Iteration** across 6 squads — holding out South Africa & Australia completely:
• Stage 1: Fast win-prob model `V(s)` nominates 1 candidate
• Stage 2: 200–250 **fresh** full-match rollouts confirm it (zero selection bias)
• Result: jumped **15.7% → 39.3%** sealed cups (`0.05%` invalid).

### Tweet 4 (Why 114 Clean GRPO Groups Beat 2,900 Noisy Ones)
Then we tested whether RL could add anything on top of an already-strong SFT model.

We sampled K=8 replies across 2,908 moments and ran strict two-stage Bonferroni confirmation. 96% were noise/ties — leaving **just 114 zero-noise groups** (44 confirmed tactical errors + 70 hallucination catches).

12 minutes of KL-anchored Offline GRPO (`kl_beta=0.05`, Halo 1.3.0 on a single Modal B200) jumped sealed cup wins **39.3% → 45.7%** — and **40% → 53%** on completely unseen Australia!

### Tweet 5 (The Mechanism — Tactical Restraint)
Look at *what* those 114 groups actually taught the model across all 3 teams:

**Base** almost never sets a defensive field (0.3–1.0%).
**ExIt SFT** learned situational tactics, but still over-attacked.
**Confirmed-Tier GRPO** learned **restraint**:
• Defensive fields doubled on IND (`9.4% → 19.4%`) & unseen AUS (`12.0% → 22.3%`)
• Risky short balls cut across the board (`30.9% → 23.0%` IND, `18.3% → 9.5%` SA, `28.5% → 19.9%` AUS)

On sealed Seed 6229 (unseen AUS vs IND), Base leaked **259/6** on identical dice; our model choked India to **175/5** and chased it in the final over.

### Tweet 6 (Links + Credits)
Everything is open-source and reproducible (trained with @WhiteCircleAI Halo 1.3.0 on @modal_labs B200/H100 for ~$23.50 total):

🌐 Interactive Writeup, Same-Dice Replays & Playable Game: `<SPACE_URL>`
🤗 Merged `gpt-oss-20b` Model: `https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo`
📊 Datasets & Sealed Results: `https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data`
💻 Code: `https://github.com/karthickpdy/halo/tree/work/cricket_captain`

Built with Cricsheet ball-by-ball data (ODC-By). Try captaining a match yourself in the Space!

---

## LinkedIn Post

**I spent the last week post-training an open-weight 20B LLM (`openai/gpt-oss-20b`) to captain a T20 World Cup cricket team — and learned why 114 clean RL examples beat 2,900 noisy ones.**

For the White Circle Halo Competition, I built a Cricsheet-calibrated T20 simulator where an LLM makes every live captaincy decision in JSON: Playing XI, toss, bowler + plan + field every over, batting aggression, and next batter after each wicket.

On **300 completely sealed World Cups** (identical ball-by-ball dice across every captain):
• **Base `gpt-oss-20b`:** 15.7% cup wins (7.82% invalid JSON / hallucinated names)
• **Hand-written tactical Rules engine:** 22.7% cup wins
• **Ours (Multi-Team Expert Iteration + Confirmed-Tier Offline GRPO):** **45.7% cup wins** (73.4% matches, **0.02%** invalid)
• **Zero-shot on completely unseen Australia** (never in train, dev, or prior evals): **53.0% vs 19.0% Base / 19.0% Rules**

**The biggest lessons came from our 4 failed runs before the breakthrough:**
1. **Audit your environment before scaling GPUs.** Our first models couldn't beat the rules engine because the original simulator had flat 8-runs/wicket tactics — and a subtle bug where promoting tailender Jasprit Bumrah to #5 gave him international #5 batting stats.
2. **Search distillation beats blind RL when you have a simulator.** Instead of asking RL to discover T20 strategy by trial and error, we ran 2 rounds of AlphaZero-style cross-fitted Expert Iteration across 6 squads (holding out South Africa & Australia completely). A lightweight win-probability model nominated 1 candidate; 200–250 fresh independent rollouts confirmed it without selection bias. That jumped sealed wins from 15.7% → 39.3%.
3. **Reward noise kills offline GRPO — strict confirmation unlocks it.** Earlier GRPO attempts either corrupted player names (without KL) or stalled on Monte Carlo noise. By applying strict two-stage Bonferroni confirmation, we threw away 96% of noisy moments and trained KL-anchored Offline GRPO (Halo 1.3.0 on one Modal B200, 12 minutes) on **just 114 zero-noise groups**. Those 114 groups taught the model **tactical restraint** — doubling defensive field usage against set batters across seen and unseen teams alike, pushing sealed cup wins from 39.3% → **45.7%** (and unseen Australia from 40% → **53%**).

Total training + 300-cup sealed evaluation spend on Modal: **~$23.50**.

You can step over-by-over through the same-dice replays (including unseen Australia holding India from 259/6 down to 175/5!) and even captain a T20 match live in the interactive Hugging Face Space:
👉 `<SPACE_URL>`

Model & datasets on Hugging Face:
• Model: `karthickpdy/cricket-captain-gptoss-20b-exit-grpo`
• Dataset: `karthickpdy/cricket-captain-exit-grpo-data`

#MachineLearning #LLM #ReinforcementLearning #GRPO #PostTraining #Cricket #OpenSourceAI #WhiteCircleHalo #Modal
