"""RL moments and their scoring, for offline GRPO.

1. Moments: decision points from World Cups on seeds 3000 and up (apart from SFT training,
   2000-2999, and the eval, 5000+), with the same captain mix, none of whose prompts is in the
   eval set. Rebuilt exactly by replay, like the eval's moments.
2. Scoring (score_groups): for each moment, several sampled replies from the model; each reply
   is parsed as the game would, and every distinct call is measured against the AI captain's
   call on the same synced playouts (common dice within a group, so the comparison between the
   group's replies is sharp). Reward = win chance gained over the AI captain's call, in points
   (1 point = 1%); an unusable reply gets INVALID_REWARD, below any call.

Output rows are Halo's offline GRPO format: {"prompt", "completions", "rewards"}.

    python3 -m cricket_captain.rl_data --build 60                     # moments -> results/rl/moments.jsonl
"""
import argparse
import json
import pathlib
import random

from cricket_captain import decision_quality as DQ
from cricket_captain import evaluate as E
from cricket_captain import llm_captain as L
from cricket_captain import records

RL = pathlib.Path(__file__).resolve().parent / "results" / "rl"
SEED0 = 3000
SAMPLES = 200
INVALID_REWARD = -20.0          # points: an unusable reply ranks below every legal call


def build(cups, rate, out):
    eval_file = E.EVAL / "moments.jsonl"
    exclude = {json.loads(line)["messages"][-1]["content"] for line in open(eval_file)}
    moments = []
    for s in range(SEED0, SEED0 + cups):
        L.run_cups(E.MomentFinder(s, rate, moments, exclude), cups=1, seed=s)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "moments.jsonl", "w") as f:
        for m in moments:
            f.write(json.dumps(m) + "\n")
    meta = {"created_at": records.now(), "cups": cups, "seeds": [SEED0, SEED0 + cups - 1], "sample_rate": rate,
            "moments": len(moments), "eval_prompts_excluded": len(open(eval_file).readlines()),
            "by_kind": {k: sum(m["kind"] == k for m in moments) for k in ("bowling", "batting", "new_batter")}}
    json.dump(meta, open(out / "meta.json", "w"), indent=2)
    return meta


class Canned:
    """A policy that gives one fixed reply (to parse a sampled reply exactly as the game would)."""
    def __init__(self, reply):
        self.reply = reply

    def __call__(self, messages, ctx):
        return self.reply


class GroupScorer(E.Scorer):
    """Replays a cup; at each listed moment scores every sampled reply against the AI captain."""

    def __init__(self, cup_seed, wanted, replies, rows):
        super().__init__(cup_seed, wanted, None, rows, 0)
        self.replies = replies

    def score(self, moment, messages, ctx):
        match, kind = ctx["match"], ctx["kind"]
        snap = match.clone()
        rules = DQ.rules_action(snap, kind)
        tag = f"rl:{self.cup_seed}:{self.count}"
        base = DQ.outcomes(snap, rules, SAMPLES, tag)
        values = {}
        out = []
        for reply in self.replies[(self.cup_seed, self.count)]:
            trace = []
            cap = L.ModelCaptain("IND", Canned(reply), trace)
            cap.decide(snap.clone(), kind)
            rec = trace[-1]
            if not rec.get("valid"):
                out.append((reply, INVALID_REWARD, None))
                continue
            action = DQ.key_of(kind, rec["action"])
            if action not in values:
                if action == rules:
                    values[action] = 0.0
                else:
                    gain, _ = DQ.paired(DQ.outcomes(snap, action, SAMPLES, tag), base)
                    values[action] = 100 * gain
            out.append((reply, values[action], list(action)))
        return {"cup_seed": self.cup_seed, "call": self.count, "kind": kind, "messages": moment["messages"],
                "scored": out, "rules": list(rules)}


def _score_cup(args):
    cup_seed, wanted, replies = args
    rows = []
    L.run_cups(GroupScorer(cup_seed, wanted, replies, rows), cups=1, seed=cup_seed)
    return rows


def score_groups(moments, replies, workers=1, samples=None):
    """moments: list of moment dicts; replies: {(cup_seed, call): [reply, ...]} -> offline GRPO rows."""
    global SAMPLES
    if samples:
        SAMPLES = samples                 # set before the workers fork, so they inherit it
    by_cup = {}
    for m in moments:
        by_cup.setdefault(m["cup_seed"], {})[m["call"]] = m
    jobs = [(c, w, replies) for c, w in sorted(by_cup.items())]
    if workers > 1:
        import multiprocessing as mp
        from cricket_captain.tournament import cup_model
        cup_model()
        with mp.get_context("fork").Pool(workers) as pool:
            parts = pool.map(_score_cup, jobs, chunksize=1)
    else:
        parts = [_score_cup(j) for j in jobs]
    rows = []
    for part in parts:
        for r in part:
            rows.append({"prompt": r["messages"],
                         "completions": [[{"role": "assistant", "content": rep}] for rep, _, _ in r["scored"]],
                         "rewards": [round(v, 3) for _, v, _ in r["scored"]],
                         "meta": {"cup_seed": r["cup_seed"], "call": r["call"], "kind": r["kind"], "rules": r["rules"],
                                  "actions": [a for _, _, a in r["scored"]]}})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", type=int, metavar="CUPS", help="build RL moments from this many cups")
    ap.add_argument("--rate", type=float, default=0.15)
    a = ap.parse_args()
    if a.build:
        print(json.dumps(build(a.build, a.rate, RL), indent=2))


if __name__ == "__main__":
    main()
