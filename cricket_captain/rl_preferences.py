"""Confirm saved offline-GRPO preferences on fresh, paired CPU playouts.

From the repo root:
    python3 -m cricket_captain.rl_preferences --groups cricket_captain/results/rl/groups-sft-k8.jsonl --out /tmp/confirmed.jsonl --workers 4

Use the new file with the rank-based offline trainer. Raw win-chance points
stay in metadata. Integer rewards are ranks within a prompt. A legal response
always ranks above an invalid one. No model inference is needed.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
from statistics import NormalDist
from tempfile import NamedTemporaryFile

from cricket_captain import decision_quality as dq
from cricket_captain import evaluate
from cricket_captain import llm_captain


def confirmed_tiers(raw, outcomes, margin):
    """Split the original ordering only where all cross-boundary pairs confirm.

    The margin is in win-probability points. Use a one-sided normal approximation
    to paired differences with a Bonferroni adjustment within the moment. The
    order is fixed by the original rollouts before seeing confirmation draws.
    """
    ordered = sorted(raw, key=raw.get)
    tiers = dict.fromkeys(ordered, 0)
    pairs = len(ordered) * (len(ordered) - 1) // 2
    if not pairs:
        return tiers
    z = NormalDist().inv_cdf(1 - 0.05 / pairs)
    confirmed = set()
    for i, lower in enumerate(ordered):
        for higher in ordered[i + 1:]:
            if raw[higher] - raw[lower] < margin:
                continue
            gain, se = dq.paired(outcomes[higher], outcomes[lower])
            if 100 * (gain - z * se) > margin:
                confirmed.add((lower, higher))
    tier = 0
    for i, action in enumerate(ordered):
        if i and all((a, b) in confirmed for a in ordered[:i] for b in ordered[i:]):
            tier += 1
        tiers[action] = tier
    return tiers


class Confirmation(evaluate.Scorer):
    def __init__(self, cup, wanted, rows, samples, margin):
        super().__init__(cup, wanted, None, rows, 0)
        self.samples = samples
        self.margin = margin

    def score(self, moment, messages, ctx):
        row = moment["row"]
        actions = row["meta"]["actions"]
        rewards = row["rewards"]
        if len(actions) != len(rewards) or len(actions) != len(row["completions"]) or not actions:
            raise ValueError("Expected one action and reward for every completion")
        if row["prompt"] != messages or "preference_check" in row["meta"]:
            raise ValueError("Expected an original group matching the replayed prompt")
        keys = [json.dumps(a) if a is not None else None for a in actions]
        raw = {}
        for key, reward in zip(keys, rewards):
            if key is not None and raw.setdefault(key, reward) != reward:
                raise ValueError("The same legal action has conflicting original rewards")
        # An independent seed namespace, shared by all actions at this moment.
        tag = f"rl-confirm-v1:{self.cup_seed}:{self.count}"
        outcomes = {}
        if raw and max(raw.values()) - min(raw.values()) >= self.margin:
            outcomes = {key: dq.outcomes(ctx["match"], json.loads(key), self.samples, tag) for key in raw}
        tiers = confirmed_tiers(raw, outcomes, self.margin)
        return {**row, "rewards": [tiers[key] if key is not None else -1 for key in keys],
                "meta": {**row["meta"], "raw_rewards": rewards,
                         "preference_check": {"tag": tag, "samples_per_action": self.samples if outcomes else 0,
                                              "margin_points": self.margin, "legal_tiers": len(set(tiers.values()))}}}


def confirm_cup(job):
    cup, wanted, samples, margin = job
    rows = []
    llm_captain.run_cups(Confirmation(cup, wanted, rows, samples, margin), cups=1, seed=cup)
    if len(rows) != len(wanted):
        raise ValueError(f"Replayed {len(rows)} of {len(wanted)} requested calls for cup {cup}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--groups", type=Path, required=True, help="original scored RL groups")
    parser.add_argument("--out", type=Path, required=True, help="new Halo JSONL file")
    parser.add_argument("--samples", type=int, default=400, help="fresh paired playouts per distinct legal action")
    parser.add_argument("--margin", type=float, default=1.0, help="minimum improvement in win-probability points")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.samples < 30 or not 0 < args.margin <= 100 or args.workers < 1:
        parser.error("use at least 30 samples, a margin in (0, 100] and a positive worker count")
    if args.out.exists():
        parser.error("choose a new output path")
    by_cup = defaultdict(dict)
    with args.groups.open() as src:
        for line in src:
            row = json.loads(line)
            meta = row["meta"]
            cup, call = meta["cup_seed"], meta["call"]
            if call in by_cup[cup]:
                raise ValueError(f"Duplicate cup {cup}, call {call}")
            by_cup[cup][call] = {"kind": meta["kind"], "messages": row["prompt"], "row": row}
    if not by_cup:
        parser.error("the groups file is empty")
    jobs = [(cup, wanted, args.samples, args.margin) for cup, wanted in by_cup.items()]
    if args.workers == 1:
        parts = [confirm_cup(job) for job in jobs]
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            parts = list(pool.map(confirm_cup, jobs))
    rows = [row for part in parts for row in part]
    # Publish only the complete file. A concurrent run cannot replace it.
    with NamedTemporaryFile("w", dir=args.out.parent) as out:
        for row in rows:
            out.write(json.dumps(row) + "\n")
        out.flush()
        os.link(out.name, args.out)
    tactical = sum(row["meta"]["preference_check"]["legal_tiers"] > 1 for row in rows)
    informative = sum(len(set(row["rewards"])) > 1 for row in rows)
    print(json.dumps({"groups": len(rows), "tactical": tactical, "validity_only": informative - tactical,
                      "all_tied": len(rows) - informative}))


if __name__ == "__main__":
    main()
