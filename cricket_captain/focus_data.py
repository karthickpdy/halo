"""Training mix that leans on the search's better-than-rules calls ("search-focused SFT").

SFT learned mostly to copy the AI captain: in its data only 17.5% of in-match labels were calls the
search confirmed better than the rules, and at temperature 0 it departs from the rules far less
often than that. This file builds a mix where those confirmed calls are a larger share (default
40%) so a further SFT pass from the SFT checkpoint learns them, while the rest are standard calls
so it does not start departing everywhere.

Inputs are sft_data.py folders (train.jsonl with labels_train.jsonl.gz, row for row). One example
per user prompt (majority label; tie to the AI captain's call); prompts in the eval set or in any
input's dev split are dropped.

    python3 -m cricket_captain.focus_data cricket_captain/results/sft <new folder> \\
        --out cricket_captain/results/focus --search-share 0.4
"""

import argparse
from collections import Counter, defaultdict
import gzip
import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent


def _user(prompt):
    return next(m["content"] for m in prompt if m["role"] == "user")


def load(folder, split):
    folder = pathlib.Path(folder)
    rows = [json.loads(l) for l in open(folder / f"{split}.jsonl")]
    metas = [json.loads(l) for l in gzip.open(folder / f"labels_{split}.jsonl.gz", "rt")]
    if len(rows) != len(metas):
        raise ValueError(f"{folder}: {len(rows)} {split} rows but {len(metas)} labels")
    return [(r["prompt"], m) for r, m in zip(rows, metas)]


def dedup(examples):
    """One example per user prompt: the most common reply, ties to the AI captain's call."""
    by = defaultdict(list)
    for prompt, meta in examples:
        by[_user(prompt)].append((prompt, meta))
    out = []
    for group in by.values():
        votes = Counter(p[-1]["content"] for p, _ in group)
        top = max(votes.values())
        best = [r for r, n in votes.items() if n == top]
        rules = [p[-1]["content"] for p, m in group if m.get("source") != "search"]
        pick = best[0] if len(best) == 1 else next((r for r in best if r in rules), best[0])
        out.append(next((p, m) for p, m in group if p[-1]["content"] == pick))
    return out


def build(folders, exclude, share, seed):
    train = dedup([e for f in folders for e in load(f, "train")])
    kept = [e for e in train if _user(e[0]) not in exclude]
    search = [e for e in kept if e[1].get("source") == "search"]
    other = [e for e in kept if e[1].get("source") != "search"]
    rng = random.Random(seed)
    n_other = min(len(other), round(len(search) * (1 - share) / share))
    pick = search + rng.sample(other, n_other)
    rng.shuffle(pick)
    stats = {"train_after_dedup": len(train), "dropped_eval_or_dev_prompt": len(train) - len(kept),
             "search_rows": len(search), "standard_rows_available": len(other), "standard_rows_used": n_other,
             "search_share": round(len(search) / len(pick), 3),
             "by_kind_search": dict(Counter(m["kind"] for _, m in search)),
             "search_gain_over_rules_mean": round(sum(float(m["gain_over_rules"]) for _, m in search) / max(1, len(search)), 4)}
    return [{"prompt": p} for p, _ in pick], stats


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folders", nargs="+", help="sft_data.py output folders")
    ap.add_argument("--out", required=True)
    ap.add_argument("--search-share", type=float, default=0.4)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if not 0 < a.search_share <= 1:
        ap.error("--search-share must be in (0, 1]")
    exclude = {_user(json.loads(l)["messages"]) for l in open(HERE / "results" / "eval" / "moments.jsonl")}
    for f in a.folders:
        exclude |= {_user(p) for p, _ in load(f, "dev")}
    rows, stats = build(a.folders, exclude, a.search_share, a.seed)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "train.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    stats.update({"inputs": [str(f) for f in a.folders], "rows": len(rows), "seed": a.seed})
    json.dump(stats, open(out / "stats.json", "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
