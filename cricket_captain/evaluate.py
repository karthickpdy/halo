"""The eval: win chance a model's captaincy calls gain over the AI captain, on held-out moments.

    python3 -m cricket_captain.evaluate --base-url http://localhost:8000/v1 --model <served model> --seed 0
    python3 -m cricket_captain.evaluate --base-url https://openrouter.ai/api/v1 --model openai/gpt-oss-20b \
        --key-env OPENROUTER_API_KEY --seed 0 --confirm-spend

The eval set (results/eval/moments.jsonl) lists decision moments from held-out World Cups
(seeds 5000 and up; training uses 2000-2999), none of whose prompts appears in the training
data. A moment is rebuilt exactly by replaying its cup with the same captain mix as training
(deterministic from the seed) up to that decision; the prompt is checked against the published
text. The model answers each moment once. Score: its call's win chance minus the AI captain's
call's win chance at that moment, both measured on the same SAMPLES playouts (synced dice, the
AI captain playing on for both sides). An unusable reply plays the AI captain's call (score 0)
and is counted. The headline is the mean, in points of win chance per decision.

--seed changes the playout dice and the request seed; the moments stay the same.
"""

import argparse
import json
import math
import pathlib
import random
import time

from cricket_captain import decision_quality as DQ
from cricket_captain import llm_captain as L
from cricket_captain import records
from cricket_captain import sft_data as S

EVAL = pathlib.Path(__file__).resolve().parent / "results" / "eval"
SEED0 = 5000
SAMPLES = 200


# ---------- building the eval set ----------

class MomentFinder(S.Collector):
    """Plays a held-out cup with the training captain mix and lists sampled in-match moments."""

    def __init__(self, cup_seed, rate, moments, exclude):
        super().__init__(S.behaviour_for(cup_seed), random.Random(f"sft:{cup_seed}"), [], cup_seed)
        self.pick = random.Random(f"eval-pick:{cup_seed}")
        self.rate, self.moments, self.exclude = rate, moments, exclude

    def __call__(self, messages, ctx):
        self.count += 1
        if ctx["kind"] in ("bowling", "batting", "new_batter") and self.pick.random() < self.rate:
            if messages[-1]["content"] not in self.exclude:
                self.exclude.add(messages[-1]["content"])      # no repeated moments within the eval set either
                inn = ctx["match"].inn
                self.moments.append({"cup_seed": self.cup_seed, "behaviour": self.behaviour, "call": self.count,
                                     "kind": ctx["kind"], "innings": inn.number, "over": inn.over_number,
                                     "ball": inn.legal, "score": [inn.runs, inn.wickets],
                                     "messages": messages})
        return self.act(messages, ctx)


def build(cups, rate, train_files, out):
    exclude = set()
    for f in train_files:
        for line in open(f):
            msgs = json.loads(line)["prompt"]
            exclude.add(next(m["content"] for m in msgs if m["role"] == "user"))
    n_excluded = len(exclude)
    moments = []
    for s in range(SEED0, SEED0 + cups):
        L.run_cups(MomentFinder(s, rate, moments, exclude), cups=1, seed=s)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "moments.jsonl", "w") as f:
        for m in moments:
            f.write(json.dumps(m) + "\n")
    meta = {"created_at": records.now(), "cups": cups, "seeds": [SEED0, SEED0 + cups - 1], "sample_rate": rate,
            "moments": len(moments), "training_prompts_excluded": n_excluded,
            "by_kind": {k: sum(m["kind"] == k for m in moments) for k in ("bowling", "batting", "new_batter")},
            "simulator_version": records.simulator_version(), "code": records.code_version()}
    json.dump(meta, open(out / "meta.json", "w"), indent=2)
    return meta


# ---------- scoring a model ----------

class Scorer(S.Collector):
    """Replays a held-out cup; at listed moments asks the model and scores its call."""

    def __init__(self, cup_seed, wanted, model, rows, seed):
        super().__init__(S.behaviour_for(cup_seed), random.Random(f"sft:{cup_seed}"), [], cup_seed)
        self.wanted, self.model, self.rows, self.seed = wanted, model, rows, seed

    def __call__(self, messages, ctx):
        self.count += 1
        m = self.wanted.get(self.count)
        if m is not None:
            if m["kind"] != ctx["kind"] or m["messages"][-1]["content"] != messages[-1]["content"]:
                raise L.ReplayMismatch(f"cup {self.cup_seed} call {self.count}: the position differs from the eval set")
            self.rows.append(self.score(m, messages, ctx))
        return self.act(messages, ctx)

    def score(self, moment, messages, ctx):     # moment and messages were checked by the caller
        match, kind = ctx["match"], ctx["kind"]
        snap = match.clone()
        trace = []
        cap = L.ModelCaptain("IND", self.model, trace)
        probe = snap.clone()                         # let the captain parse and apply the reply on a copy
        cap.decide(probe, kind)
        rec = trace[-1]
        rules = DQ.rules_action(snap, kind)
        actual = DQ.key_of(kind, rec["action"]) if rec.get("valid") else rules
        tag = f"eval:{self.seed}:{self.cup_seed}:{self.count}"
        if actual == rules:
            gain, se = 0.0, 0.0
        else:
            a = DQ.outcomes(snap, actual, SAMPLES, tag)
            b = DQ.outcomes(snap, rules, SAMPLES, tag)
            gain, se = DQ.paired(a, b)
        return {"cup_seed": self.cup_seed, "call": self.count, "kind": kind, "valid": bool(rec.get("valid")),
                "error": rec.get("error"), "reply": rec.get("reply"), "action": list(actual), "rules": list(rules),
                "same_as_rules": actual == rules, "gain": round(gain, 4), "gain_se": round(se, 4),
                "api": rec.get("call")}


def _score_cup(args):
    cup_seed, wanted, model, seed = args
    rows = []
    L.run_cups(Scorer(cup_seed, wanted, model, rows, seed), cups=1, seed=cup_seed)
    return rows, dict(getattr(model, "usage", {}))


def score_model(model, seed, moments_file, limit=None, workers=1):
    """Score a model on the eval moments. workers > 1 scores cups in parallel (concurrent requests
    to the model server and parallel playouts); results are identical either way."""
    moments = [json.loads(line) for line in open(moments_file)]
    if limit:
        moments = moments[:limit]
    by_cup = {}
    for m in moments:
        by_cup.setdefault(m["cup_seed"], {})[m["call"]] = m
    jobs = [(cup_seed, wanted, model, seed) for cup_seed, wanted in sorted(by_cup.items())]
    if workers > 1:
        import multiprocessing as mp
        from cricket_captain.tournament import cup_model
        cup_model()                                  # fit once, before the workers fork
        with mp.get_context("fork").Pool(workers) as pool:
            parts = pool.map(_score_cup, jobs, chunksize=1)
    else:
        parts = [_score_cup(j) for j in jobs]
    rows = [r for part, _ in parts for r in part]
    if hasattr(model, "usage"):                      # add up the workers' API usage
        from collections import Counter
        total = Counter()
        for _, u in parts:
            total.update(u)
        model.usage = total if workers > 1 else model.usage
    return rows


def summarize(rows):
    def stat(xs):
        if not xs:
            return {"mean": None, "se": None, "n": 0}
        m = sum(xs) / len(xs)
        se = math.sqrt(sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs))
        return {"mean": round(100 * m, 3), "se": round(100 * se, 3), "n": len(xs)}
    return {"points_gained_per_decision": stat([r["gain"] for r in rows]),
            "by_kind": {k: stat([r["gain"] for r in rows if r["kind"] == k]) for k in ("bowling", "batting", "new_batter")},
            "invalid_rate": round(sum(not r["valid"] for r in rows) / max(1, len(rows)), 4),
            "same_as_rules": round(sum(r["same_as_rules"] for r in rows) / max(1, len(rows)), 4)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", help="model name at the endpoint")
    ap.add_argument("--base-url", default="http://localhost:8000/v1")
    ap.add_argument("--key-env", default="OPENROUTER_API_KEY", help="environment variable holding the API key, if any")
    ap.add_argument("--env-file", help="read KEY=VALUE lines (e.g. the API key) from this file")
    ap.add_argument("--effort", default="low", help="reasoning effort ('' to omit, 'off' to turn thinking off)")
    ap.add_argument("--temperature", type=float, default=0.0,
                    help="sampling temperature; 0 (default) gives each model's most likely call, the lowest-noise score")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--moments", default=str(EVAL / "moments.jsonl"))
    ap.add_argument("--out", help="write the per-moment scores and summary here (default: runs/eval-<model>-<seed>)")
    ap.add_argument("--confirm-spend", action="store_true", help="required for a paid API (e.g. OpenRouter)")
    ap.add_argument("--policy", choices=("chat", "rules", "random"), default="chat",
                    help="rules/random score the reference captains (no model)")
    ap.add_argument("--build", type=int, metavar="CUPS", help="build the eval set from this many held-out cups")
    ap.add_argument("--rate", type=float, default=0.12, help="with --build: share of in-match decisions sampled")
    ap.add_argument("--workers", type=int, default=1, help="score this many cups in parallel")
    ap.add_argument("--limit", type=int, help="score only the first N moments (a quick check)")
    a = ap.parse_args()
    if a.build:
        train = [pathlib.Path(S.OUT) / "train.jsonl", pathlib.Path(S.OUT) / "dev.jsonl"]
        print(json.dumps(build(a.build, a.rate, [f for f in train if f.exists()], EVAL), indent=2))
        return
    if a.policy == "rules":
        model, name = L.RulesPolicy(), "rules"
    elif a.policy == "random":
        model, name = L.RandomPolicy(a.seed), "random"
    else:
        if not a.model:
            raise SystemExit("--model is required (the model name the endpoint serves)")
        if "openrouter" in a.base_url and not a.confirm_spend:
            raise SystemExit("this endpoint is paid: re-run with --confirm-spend")
        if a.env_file:
            L.load_env_file(a.env_file)
        model = L.ChatPolicy(a.model, a.base_url, a.key_env, reasoning_effort=a.effort or None, seed=a.seed,
                             temperature=a.temperature)
        name = a.model.replace("/", "_")
    t0 = time.time()
    rows = score_model(model, a.seed, a.moments, limit=a.limit, workers=a.workers)
    summary = {"model": a.model or name, "endpoint": a.base_url if a.policy == "chat" else None, "seed": a.seed,
               "settings": model.settings() if hasattr(model, "settings") else None, "limit": a.limit,
               "moments": len(rows), "samples_per_option": SAMPLES, **summarize(rows),
               "usage": dict(getattr(model, "usage", {})) or None, "seconds": round(time.time() - t0),
               "created_at": records.now(), "simulator_version": records.simulator_version()}
    out = pathlib.Path(a.out or pathlib.Path(__file__).resolve().parent / "runs" / f"eval-{name}-seed{a.seed}")
    out.mkdir(parents=True, exist_ok=True)
    records.write_jsonl_gz(out / "scores.jsonl.gz", rows)
    json.dump(summary, open(out / "summary.json", "w"), indent=2)
    p = summary["points_gained_per_decision"]
    print(json.dumps(summary, indent=2))
    print(f"SCORE {p['mean']:+.3f} points of win chance per decision over the AI captain (se {p['se']:.3f}, "
          f"n {p['n']}, invalid {summary['invalid_rate']:.1%})")


if __name__ == "__main__":
    main()
