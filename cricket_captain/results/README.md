# Captain's call: recorded runs

Every World Cup played for this project, with who captained, every decision and every ball.
Ball-by-ball data behind the simulator: Cricsheet (cricsheet.org), Open Data Commons
Attribution License. The simulator, prompts and these records: this repository.

## Layout

```
baseline/<run>/            one folder per run (a captain on the same three World Cups, seeds 1000-1002)
    manifest.json          run id, date, captain (model id, endpoint, temperature, max tokens,
                           reasoning setting), opponents, seeds, code commit, simulator version,
                           usage, cost, headline metrics
    decisions.jsonl.gz     one line per decision
    matches.jsonl.gz       one line per match (all 15 matches of every cup, AI v AI included)
    cups.jsonl             one line per cup: final group tables, every result, champion
decision_quality/          every judged in-match call of each baseline run, and summaries
```

Runs in `baseline/`: `oss20b`, `oss120b`, `gemma4`, `qwen35_9b`, `inkling2s`, `luna` (models
through OpenRouter) and `rules`, `random` (reference captains, no model calls).

## A decision (decisions.jsonl.gz)

| Field | Meaning |
|---|---|
| `run_id`, `captain`, `match_id`, `cup_seed`, `fixture`, `seq` | which run, who decided, which match, order in the run |
| `kind` | `xi`, `toss`, `bowling`, `batting`, `new_batter` |
| `innings`, `over`, `ball`, `batting`, `score`, `target` | the position when the call was made (in-match calls) |
| `messages` | the exact prompt (system and user messages) |
| `reply` | the model's raw reply |
| `action` | the parsed call, when the reply was usable |
| `valid`, `error`, `fallback` | whether it was usable; if not, why, and that the AI captain's call was played |
| `call` | the API call: id, provider, prompt, completion and reasoning tokens, finish reason, and the model's reasoning text when it returns one (runs recorded after 2026-12-09; the baseline sweep predates it, so its reasoning was not kept) |
| `seconds` | time the call took |

## A match (matches.jsonl.gz)

`match_id`, `cup_seed`, `fixture`, `stage`, `date`, `venue`, `pitch`, `dew`; `captains` (team:
model id, "person (web game)" or the AI captain); `teams` (XI in batting order, keeper); `toss`
(winner, choice); `innings` (runs, wickets, overs, extras, target, batting card with dismissals,
bowling card, fall of wickets, runs per over); `result`, `final_result` (with any super over),
`winner`; `deliveries` (every ball: over, ball, bowler, batter, outcome, runs, score, wickets,
player out, commentary); `decisions` (how many of the captain's calls belong to this match);
`real_2024` (what happened in the real match, for reference only); `win_chance` (India's
matches: India's chance of winning at the start of every over and at the end, from 100
playouts of the rest of the match with the AI captain continuing for both sides; null for
matches without India).

## Checking and replaying

A match is fully determined by its cup seed and the captain's replies (synced dice: each
ball's luck depends only on its place in the match). Rebuild a run without the model, checking
that every prompt equals the recorded one:

```bash
python3 -m cricket_captain.llm_captain --replay cricket_captain/results/baseline/oss20b/decisions.jsonl.gz --cups 3 --seed 1000
```

The prompts and replies hold game content only: no keys, no personal data (checked before
each commit).

## Web games

Matches played in the browser are saved to `runs/web/` (not committed) with the same match
record, the person's decisions and the conditions.
