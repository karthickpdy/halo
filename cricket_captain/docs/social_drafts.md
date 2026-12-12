# Social Media Drafts — CrickSim (`gpt-oss-20b` + White Circle Halo)

> **Best posting window:** Saturday Dec 12, **8:00–9:30 AM PT** (US morning + Europe afternoon + India 9:30–11:00 PM IST prime time).
> **Video to attach to Tweet 1 & LinkedIn:** `cricket_captain/results/cricksim_x_15s.mp4` (`1920×1080`, 15s, 0.62 MB).
> **X algorithm tip:** Keep **no external links in Tweet 1** (video + text only) — links live in Tweet 2 and Tweet 6 so X doesn't throttle reach.

---

## X (Twitter) Thread (Use Tweet 1 URL for `finetune.post` in `competition/submission.yaml`)

### Tweet 1 *(Attach `cricksim_x_15s.mp4` — NO link in Tweet 1!)*
I'm not an ML researcher — I'm a builder and cricket fan who entered the @whitecircle Halo competition with a simple question:

Can you teach an open-weight 20B LLM (`openai/gpt-oss-20b`) to actually captain a T20 World Cup?

I built **CrickSim** from real match data, trained the model, and evaluated it across **300 held-out T20 World Cups** (same match luck for every captain):
- Before training: **47 / 300** trophies (**15.7%**)
- After training: **137 / 300** trophies (**45.7%**)

And on **Australia** — a squad it NEVER saw once during training — it jumped from **19/100** to **53/100**.

What I built, what broke along the way, and how you can play it yourself 🧵👇

---

### Tweet 2 *(Drop the live Space link right here)*
First — you can actually **play CrickSim live right in your browser** (zero installs) and watch 3D replays of the AI vs itself on identical dice:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

Even if you don't follow cricket, the game is a 20-turn risk/reward strategy puzzle:
- Pick your starting 11
- Every over, choose your bowler, bowling target, and attacking vs defensive field
- When batting, decide when to play safe vs swing for the fences

Every decision is a live JSON call from the model.

---

### Tweet 3 *(The relatable failure story)*
The honest part: **my first 4 training runs completely flopped.**

The model kept stalling around basic hand-written rules. Looking closely at the match logs taught me way more than tweaking hyperparameters:
- I caught a hilarious bug in my own simulator where promoting bowler Jasprit Bumrah up the batting order accidentally turned him into a star batter.
- An early RL run broke the model's formatting and had it hallucinating player names like `"Suryak Kumar Yadav"`.
- Letting the model play full games against itself mostly generated noise because one move in Over 1 sends two games down totally different paths.

---

### Tweet 4 *(Training styles anyone can understand)*
Once the game mechanics were fixed, two simple training ideas unlocked the whole jump:

1. **Let the simulator be the coach (Expert Iteration):** Instead of making the model guess blindly, we replayed tough match situations 200+ times in the simulator to see which call *actually* won more games, then fine-tuned the model on those verified calls. That alone jumped wins from **15.7% → 39.3%**.

2. **A tiny, clean RL polish:** Most cricket calls are close coin flips. When we threw away 96% of noisy moments and ran just **12 minutes of RL (GRPO)** on **114 crystal-clear mistakes**, trophy wins jumped again from **39.3% → 45.7%** (and **40% → 53%** on unseen Australia).

---

### Tweet 5 *(What it actually learned — real cricket, not just stats)*
The coolest part was watching *how* the model's cricket brain changed.

Before training, `gpt-oss-20b` swung wildly and set a defensive field less than **1%** of the time.

After training, it learned real tactical restraint — across teams it had never even seen:
- Spreading fielders to the boundary rope against set hitters
- Cutting back on risky short-pitched overs
- Targeting the stumps with Bumrah at key moments (turning a 9-wicket blowout against Australia into a 3-run last-over thriller on the exact same dice)

---

### Tweet 6 *(Humble wrap-up + open-source links)*
Total GPU bill for the final training + 300-World-Cup eval was **~$23.50** on @modal using @whitecircle Halo 1.3.0, with player ratings built from public Cricsheet data.

If you want the deeper engineering writeup, open weights, or want to try captaining India vs South Africa yourself:
- Play Live & 3D Replays: https://huggingface.co/spaces/karthickpdy/cricket-captain-halo
- Model Weights: https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Training Data: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data
- Code: https://github.com/karthickpdy/halo/tree/work/cricket_captain

Would love to see if anyone can out-captain the model in the Play Live tab!

---

## LinkedIn Post *(Attach `cricksim_x_15s.mp4`)*

**I'm not an ML researcher — I'm a builder and cricket fan who wanted to see if you can teach an open-weight 20B LLM (`openai/gpt-oss-20b`) to actually captain a T20 World Cup.**

For the White Circle Halo competition, I built **CrickSim** — a live T20 World Cup cricket simulator calibrated from real historical ball-by-ball data (Cricsheet) — and set out to train the model to make every live captaincy call: picking the starting 11, choosing bowlers and field placements every over, and managing batting risk on every ball.

Evaluated across **300 held-out T20 World Cups** (identical match luck for every captain, with **South Africa and Australia** held out 100% from training):
- **Before training (Base `gpt-oss-20b`):** 47 / 300 trophies (**15.7%**, with 7.82% invalid / hallucinated calls)
- **After training:** **137 / 300 trophies (45.7%)**, winning 73.4% of individual matches with just **0.02%** invalid calls
- **On Australia (a squad it never saw once during training):** jumped from **19/100** to **53/100**

**What broke along the way — and what actually worked:**
- **My first 4 training runs flopped.** Auditing the match logs taught me way more than blindly turning knobs: I found a funny simulator bug where promoting bowler Jasprit Bumrah up the batting order accidentally gave him star-batter stats, and an unanchored RL run that started hallucinating player names like `"Suryak Kumar Yadav"`.
- **Let the simulator be the coach (Expert Iteration):** Instead of making the model guess blindly through trial-and-error, we replayed tough situations 200+ times in the simulator to find the call that actually won more games, then fine-tuned the model on those verified calls. That lifted trophy wins from **15.7% → 39.3%**.
- **114 clean RL mistakes beat thousands of noisy ones:** Most cricket moments are close coin flips. Filtering out 96% of noisy ties and running just **12 minutes of RL (GRPO)** with White Circle Halo on **114 crystal-clear mistakes** taught the model real tactical restraint — doubling defensive field placements against settled batters and pushing wins from **39.3% → 45.7%** (and **40% → 53%** on unseen Australia).

Total Modal GPU bill for the final training + 300-World-Cup evaluation: **~$23.50**.

You can **play CrickSim live right in your browser** (zero installs — runs our Python engine in WebAssembly), watch side-by-side 3D Hawk-Eye replays on identical luck, or read the full writeup here:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

Open-weight model & dataset on Hugging Face:
- Model: https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Dataset: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data

#MachineLearning #LLM #ReinforcementLearning #GRPO #PostTraining #OpenSourceAI #Cricket #Modal #WhiteCircle
