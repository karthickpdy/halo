"""Self-play training data (reward-filtered self-training, as in ReST/RAFT): from World Cups a captain played
several times on the same seeds and dice, keep the calls that went with winning.

A group is one India match (cup seed, fixture) as played in each play that reached it. A play's advantage is
its result (win 1, loss 0) minus the group's mean; groups every play won or every play lost carry no signal.
Each distinct (prompt, reply) in a group is scored by the summed advantage of the plays that made it, so calls
every play made alike cancel out; those scoring above zero become SFT rows in the format of sft_data.py.

    python3 -m cricket_captain.selfplay_data <plays dir> --out cricket_captain/results/selfplay/round1 \
        --mix-sft 2000

<plays dir> holds play<k>/cup<seed>/ run folders (train/modal_eval.py::cups_main with --plays). Prompts in
the eval set (results/eval/moments.jsonl) are never written."""
import argparse
import gzip
import json
import pathlib
import random
import re
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
EVAL_MOMENTS = HERE / "results" / "eval" / "moments.jsonl"
SFT_TRAIN = HERE / "results" / "sft" / "train.jsonl"
_JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def _jsonl_gz(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def canonical_reply(reply):
    """The reply's JSON object, re-serialized as the SFT labels are; None if there is none."""
    for text in (reply.strip(), *(m.group(0) for m in [_JSON_BLOCK.search(reply)] if m)):
        try:
            obj = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict):
            return json.dumps(obj)
    return None


def _user_text(messages):
    return next(m["content"] for m in messages if m["role"] == "user")


def load_plays(root):
    """{(cup seed, fixture): {play: (india won, [decisions])}} over every play folder under root."""
    groups = defaultdict(dict)
    for cup_dir in sorted(root.glob("play*/cup*")):
        if not (cup_dir / "manifest.json").exists():
            continue
        play = int(cup_dir.parent.name.removeprefix("play"))
        decisions = defaultdict(list)
        for d in _jsonl_gz(cup_dir / "decisions.jsonl.gz"):
            decisions[d["fixture"]].append(d)
        for m in _jsonl_gz(cup_dir / "matches.jsonl.gz"):
            if "IND" in m["teams"]:
                groups[(m["cup_seed"], m["fixture"])][play] = (int(m["winner"] == "IND"), decisions[m["fixture"]])
    return groups


def select(groups, exclude, min_score=0.0):
    """SFT rows from the calls with positive summed advantage, and the counts behind them."""
    stats = Counter()
    rows = []
    for plays in groups.values():
        stats["groups"] += 1
        if len(plays) < 2:
            stats["groups_single_play"] += 1
            continue
        results = [won for won, _ in plays.values()]
        mean = sum(results) / len(results)
        stats["matches"] += len(results)
        stats["matches_won"] += sum(results)
        if mean in (0.0, 1.0):
            stats["groups_all_won" if mean == 1.0 else "groups_all_lost"] += 1
            continue
        stats["groups_split"] += 1
        score, example = defaultdict(float), {}
        for won, decisions in plays.values():
            for d in decisions:
                reply = canonical_reply(d["reply"]) if d.get("valid") else None
                if reply is None:
                    continue
                key = (_user_text(d["messages"]), reply)
                score[key] += won - mean
                example[key] = d
        for key, s in score.items():
            stats["distinct_calls"] += 1
            if s <= min_score:
                continue
            if key[0] in exclude:
                stats["dropped_eval_prompt"] += 1
                continue
            d = example[key]
            stats[f"kept_{d['kind']}"] += 1
            rows.append({"prompt": [dict(m) for m in d["messages"]] + [{"role": "assistant", "content": key[1]}]})
    return rows, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("plays", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--mix-sft", type=int, default=0, help="also write this many random rows of the SFT data")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-score", type=float, default=0.0,
                    help="keep calls whose summed advantage is above this (0.4: clearly went with winning)")
    a = ap.parse_args()
    exclude = {_user_text(json.loads(line)["messages"]) for line in open(EVAL_MOMENTS)}
    rows, stats = select(load_plays(a.plays), exclude, a.min_score)
    rng = random.Random(a.seed)
    selected = len(rows)
    if a.mix_sft:
        sft = [json.loads(line) for line in open(SFT_TRAIN)]
        rows += rng.sample(sft, min(a.mix_sft, len(sft)))
    rng.shuffle(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "train.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    stats = {"plays_dir": str(a.plays), "min_score": a.min_score, "rows": len(rows), "selfplay_rows": selected, "mixed_sft_rows": len(rows) - selected,
             "share_of_groups_split": round(stats["groups_split"] / max(1, stats["groups"] - stats["groups_single_play"]), 3),
             "india_match_win_rate": round(stats["matches_won"] / max(1, stats["matches"]), 3), **stats}
    json.dump(stats, open(a.out / "stats.json", "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
