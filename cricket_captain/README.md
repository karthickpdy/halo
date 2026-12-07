# Cricket captain: post-training an LLM to captain a T20 match

Work in progress for the Halo Competition (post-training track; the model is not
yet final, most likely gpt-oss-20b).

A ball-by-ball T20 match engine fitted to real IPL data. A language model makes
the captain's decisions: who bowls each over and the field setting first, then
batting intent, the batting order and the toss. Simulated futures grade every
decision as the win probability it gains or loses. That grade measures current
models, labels SFT data, and is the reward for Halo environment GRPO.

Showcase replays: CSK's 2021 IPL final win over KKR and the rain-reduced 2023
final win over GT.

- Design spec, with data splits and validation thresholds fixed before fitting:
  [docs/simulator_design.md](docs/simulator_design.md)
- Status: design only. No simulator, model run or result exists yet.

## Data

Ball-by-ball data from [Cricsheet](https://cricsheet.org), used under the Open
Data Commons Attribution License (ODC-By). The downloads are not committed.
