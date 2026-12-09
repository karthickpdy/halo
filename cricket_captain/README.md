# Captain's call: post-training an LLM to captain a T20 match

Work in progress for the Halo Competition (post-training track `ft-gpt-oss`).

A T20 match engine fitted to real ball-by-ball data, played as a captaincy
game: pick an XI from a squad of 15 for the conditions, win the toss, then run
the match live with batting aggression, a bowling plan, plans and fields per
bowler, and the next batter after each wicket. Every decision can be graded by
replaying the match from that moment with each alternative. The same decisions
are exposed as JSON so a model can play, be measured and be trained (SFT, then
Halo environment GRPO).

Two ways to play: the 2024 T20 World Cup from the Super 8 (captain India through
three group matches, the semi-final and the final; every other match is AI v AI),
or just the final against South Africa. Player ratings use only earlier matches.

## Play

```bash
python3 -m cricket_captain.server        # then open http://127.0.0.1:8765
```

Standard library only. The first start downloads Cricsheet data (about 20 MB)
and fits the ratings (a few seconds).

## Check

```bash
python3 -m unittest discover -s cricket_captain/tests -t .   # 45 tests
python3 -m cricket_captain.replay --n 2000                   # replay real IPL finals against reality
python3 -m cricket_captain.replay --season 2023               # league-wide scoring check
```

## Files

| File | What it does |
|---|---|
| `cricsheet.py` | Download and parse Cricsheet IPL and T20I JSON |
| `ballmodel.py` | Fitted ball-outcome model and player ratings |
| `mechanics.py` | Hand-set game knobs: aggression, plans, fields, matchups, pitch, dew, form |
| `squads.py` | Squads of 15 with batting hands and bowling styles, conditions, scenarios |
| `engine.py` | Match rules, standing orders, decision points, AI captains |
| `game.py` | Team selection, bowling plans, toss, live game, captain's report |
| `tournament.py` | The 2024 World Cup from the Super 8: tables, net run rate, super overs, knockouts |
| `server.py`, `web/` | The web game |
| `replay.py`, `presets.py` | Validation against real IPL finals |
| `docs/` | Design spec and project log |

What is fitted and what is hand-set is listed in [docs/log.md](docs/log.md).

## Data

Ball-by-ball data from [Cricsheet](https://cricsheet.org), used under the Open
Data Commons Attribution License (ODC-By). The downloads are not committed.
