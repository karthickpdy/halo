# Social Media Drafts — CrickSim (`gpt-oss-20b` + White Circle Halo)

> **Best posting window:** Saturday Dec 12, **8:00–9:30 AM PT** (US morning + Europe afternoon + India 9:30–11:00 PM IST prime time).
> **Video to attach to Tweet 1 & LinkedIn:** `cricket_captain/results/cricksim_launch_vo.mp4` (`1920×1080`, 33.6s narrated, 1.64 MB).
> **X algorithm tip:** Keep **no external links in Tweet 1** (video + text only) — links live in Tweet 2 and Tweet 6 so X doesn't throttle reach.

---

## X (Twitter) Thread (Use Tweet 1 URL for `finetune.post` in `competition/submission.yaml`)

### Tweet 1 *(Attach `cricksim_launch_vo.mp4` — NO link in Tweet 1!)*
Can you teach an open-weight 20B LLM (`openai/gpt-oss-20b`) to actually captain a T20 World Cup?

For the @whitecircle Halo competition (sponsored by @modal & @huggingface), I built **CrickSim** — a full T20 cricket strategy game from real match data that an LLM can actually play live, making every captaincy call over by over.

Then I trained `gpt-oss-20b` to play it and evaluated it across **300 held-out T20 World Cups** (same match luck for every captain):
- Before training: **47 / 300** trophies (**15.7%**)
- After training: **137 / 300** trophies (**45.7%**)

And on **Australia** — a squad it NEVER saw once during training — it jumped from **19/100** to **53/100**.

(Full disclosure: I'm not an ML researcher — just a builder & cricket fan.)

What I built, how I trained it, and how you can play it yourself 🧵👇

---

### Tweet 2 *(High-level arc + live Space link)*
Here's the high-level arc of what we did:
1. Built **CrickSim** — a 20-turn risk/reward cricket game (pick your 11, choose bowlers, set attacking/defensive fields, and manage batting aggression every over).
2. Hooked it up to base `gpt-oss-20b` via live JSON calls to measure our baseline (15.7% World Cups won).
3. Trained it with 2 rounds of simulator-guided SFT (Expert Iteration) + a focused RL (GRPO) pass to reach **45.7%**.

Best part: you can **play CrickSim live right in your browser** (zero installs) and watch 3D replays of the AI vs itself on identical dice:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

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
Big thanks to @whitecircle, @modal, and @huggingface for running the Halo competition and making open-weight post-training this accessible! Total GPU spend across all experiments and the final 300-World-Cup eval was **~$70 in @modal credits**, with player ratings built from public Cricsheet data.

Try captaining India vs South Africa yourself or inspect the full writeup & open weights:
- Play Live & 3D Replays: https://huggingface.co/spaces/karthickpdy/cricket-captain-halo
- Model Weights: https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Training Data: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data
- Code: https://github.com/karthickpdy/halo/tree/work/cricket_captain

Would love to see if anyone can out-captain the model in the Play Live tab — and if you have ideas to improve the simulator, try new training methods, or add formats/models, feel free to open a PR or HMU!

---

## LinkedIn Post *(Attach `cricksim_launch_vo.mp4`)*

**Can you teach an open-weight 20B LLM (`openai/gpt-oss-20b`) to actually captain a T20 World Cup?** *(Full disclosure: I'm not an ML researcher — just a builder and cricket fan.)*

For the White Circle Halo competition, I built **CrickSim** — a live T20 World Cup cricket simulator calibrated from real historical ball-by-ball data (Cricsheet) — and set out to train the model to make every live captaincy call: picking the starting 11, choosing bowlers and field placements every over, and managing batting risk on every ball.

Evaluated across **300 held-out T20 World Cups** (identical match luck for every captain, with **South Africa and Australia** held out 100% from training):
- **Before training (Base `gpt-oss-20b`):** 47 / 300 trophies (**15.7%**, with 7.82% invalid / hallucinated calls)
- **After training:** **137 / 300 trophies (45.7%)**, winning 73.4% of individual matches with just **0.02%** invalid calls
- **On Australia (a squad it never saw once during training):** jumped from **19/100** to **53/100**

**What broke along the way — and what actually worked:**
- **My first 4 training runs flopped.** Auditing the match logs taught me way more than blindly turning knobs: I found a funny simulator bug where promoting bowler Jasprit Bumrah up the batting order accidentally gave him star-batter stats, and an unanchored RL run that started hallucinating player names like `"Suryak Kumar Yadav"`.
- **Let the simulator be the coach (Expert Iteration):** Instead of making the model guess blindly through trial-and-error, we replayed tough situations 200+ times in the simulator to find the call that actually won more games, then fine-tuned the model on those verified calls. That lifted trophy wins from **15.7% → 39.3%**.
- **114 clean RL mistakes beat thousands of noisy ones:** Most cricket moments are close coin flips. Filtering out 96% of noisy ties and running just **12 minutes of RL (GRPO)** with White Circle Halo on **114 crystal-clear mistakes** taught the model real tactical restraint — doubling defensive field placements against settled batters and pushing wins from **39.3% → 45.7%** (and **40% → 53%** on unseen Australia).

Total GPU spend across all experiments and the final 300-World-Cup evaluation: **~$70 in Modal credits**.

You can **play CrickSim live right in your browser** (zero installs — runs our Python engine in WebAssembly), watch side-by-side 3D Hawk-Eye replays on identical luck, or read the full writeup here:
https://huggingface.co/spaces/karthickpdy/cricket-captain-halo

Open-weight model & dataset on Hugging Face:
- Model: https://huggingface.co/karthickpdy/cricket-captain-gptoss-20b-exit-grpo
- Dataset: https://huggingface.co/datasets/karthickpdy/cricket-captain-exit-grpo-data

#MachineLearning #LLM #ReinforcementLearning #GRPO #PostTraining #OpenSourceAI #Cricket #Modal #WhiteCircle
