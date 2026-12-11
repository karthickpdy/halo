"""SFT data: real match moments, labelled with the simulator's best call.

Moments. World Cups on seeds kept apart from every evaluation seed, with India captained by a
behaviour mix so the data covers sensible and messy positions alike: the AI captain (60% of
cups), the AI captain with 30% random calls (20%), random legal answers (20%). At sampled
decisions the exact prompt a model would see is recorded; the match then carries on with the
behaviour captain's own call, so labels never steer the positions.

Labels (in-match calls), by synced rollouts with the AI captain playing on for both sides:
  bowling     rank every legal bowler (mix plan, balanced field), then every plan x field for
              the best bowler
  batting     every combination of levels for the two batters
  new batter  every waiting batter at a balanced start, then every level for the best
The top candidates and the AI captain's call are re-measured on fresh rollouts. The label is
the best candidate when it beats the AI captain's call by more than MIN_GAIN and GAIN_SE
standard errors; otherwise it is the AI captain's call ("when unsure, play the standard call").
XI labels are India's real XI for the fixture; toss labels follow the AI captain. Neither is
optimised.

Output (results/sft/): train.jsonl and dev.jsonl in Halo's SFT format ({"prompt": [system,
user, assistant]}, the assistant turn being the JSON reply), and labels_<split>.jsonl.gz with
each example's position, candidates' values, gain and label source. Train and dev differ by
cup seed.

    python3 -m cricket_captain.sft_data --cups 150 --workers 8
"""

import argparse
import json
import multiprocessing as mp
import pathlib
import random
import time

from cricket_captain import decision_quality as DQ
from cricket_captain import llm_captain as L
from cricket_captain import mechanics as mx
from cricket_captain import records

OUT = pathlib.Path(__file__).resolve().parent / "results" / "sft"
SEED0 = 2000                    # training moments: seeds 2000 and up (evaluation uses 1000-1999, 5000+)
DEV_EVERY = 10                  # one block of 10 consecutive seeds in every 100 goes to dev (all behaviours)
SAMPLE = 0.35                   # share of in-match decisions labelled
RANK, CONFIRM = 40, 200
MIN_GAIN, GAIN_SE = 0.01, 1.5


def behaviour_for(cup_seed):
    k = cup_seed % 10
    return "rules" if k < 6 else ("noisy" if k < 8 else "random")


def full_name(team, n):
    return team.attrs[n].full


def reply_for(kind, key, snap):
    """The JSON reply that states a call, in the prompt's format and with full names."""
    inn = snap.inn
    if kind == "bowling":
        return json.dumps({"bowler": full_name(inn.bowling, key[1]), "plan": key[2], "field": key[3]})
    if kind == "batting":
        levels = dict(key[1])
        order = [b for b in (inn.striker, inn.non_striker) if b in levels]
        return json.dumps({"aggression": {full_name(inn.batting, b): levels[b] for b in order}})
    return json.dumps({"batter": full_name(inn.batting, key[1]), "aggression": key[2]})


def ranked(snap, cands, tag):
    return {k: sum(DQ.outcomes(snap, k, RANK, f"rank:{tag}")) / RANK for k in cands}


def search(snap, kind, tag):
    """Best calls found by staged search, and the AI captain's call."""
    inn = snap.inn
    rules = DQ.rules_action(snap, kind)
    if kind == "bowling":
        stage1 = ranked(snap, [("bowling", b, "mix", "balanced") for b in inn.legal_bowlers()], f"{tag}:b")
        best_bowler = max(stage1, key=lambda k: stage1[k])[1]
        stage2 = ranked(snap, [("bowling", best_bowler, p, f) for p in mx.PLANS for f in mx.FIELDS], f"{tag}:pf")
        pool = {**stage1, **stage2}
    elif kind == "batting":
        crease = [b for b in (inn.striker, inn.non_striker) if b]
        combos = [{crease[0]: a} if len(crease) == 1 else {crease[0]: a, crease[1]: b}
                  for a in mx.AGGRESSION for b in (mx.AGGRESSION if len(crease) > 1 else [None])]
        pool = ranked(snap, [("batting", tuple(sorted(c.items()))) for c in combos], f"{tag}:agg")
    else:
        stage1 = ranked(snap, [("new_batter", b, "balanced") for b in inn.yet_to_bat], f"{tag}:who")
        best_batter = max(stage1, key=lambda k: stage1[k])[1]
        stage2 = ranked(snap, [("new_batter", best_batter, lv) for lv in mx.AGGRESSION], f"{tag}:lvl")
        pool = {**stage1, **stage2}
    top = sorted(pool, key=lambda k: -pool[k])[:3]
    return rules, top, pool


def label(snap, kind, tag):
    rules, top, pool = search(snap, kind, tag)
    keys = list(dict.fromkeys(top + [rules]))
    conf = {k: DQ.outcomes(snap, k, CONFIRM, f"confirm:{tag}") for k in keys}
    mean = {k: sum(v) / CONFIRM for k, v in conf.items()}
    best = max(keys, key=lambda k: mean[k])
    gain, se = DQ.paired(conf[best], conf[rules])
    clear = best != rules and gain > max(MIN_GAIN, GAIN_SE * se)
    target = best if clear else rules
    return target, {"source": "search" if clear else "rules", "gain_over_rules": round(gain, 4),
                    "gain_se": round(se, 4), "value_target": round(mean[target], 4),
                    "value_rules": round(mean[rules], 4), "best": list(best), "rules": list(rules),
                    "n_candidates": len(pool)}


class Collector:
    """Behaviour policy that also records labelled examples at sampled decisions."""
    name = "sft data collector"

    def __init__(self, behaviour, rng, examples, cup_seed):
        self.behaviour, self.rng, self.examples, self.cup_seed = behaviour, rng, examples, cup_seed
        self.rules, self.random = L.RulesPolicy(), L.RandomPolicy(rng.randrange(1 << 30))
        self.count = 0

    def act(self, messages, ctx):
        if self.behaviour == "random" or (self.behaviour == "noisy" and self.rng.random() < 0.3):
            return self.random(messages, ctx)
        return self.rules(messages, ctx)

    def __call__(self, messages, ctx):
        kind = ctx["kind"]
        self.count += 1
        if kind == "xi":
            cup, fx = ctx["cup"], ctx["fixture"]
            xi = cup.real_xi(fx, cup.human)
            self.examples.append(self.example(messages, json.dumps({"xi": [ctx["names"].full[n] for n in xi]}),
                                              {"kind": kind, "fixture": fx.id, "source": "real_xi"}))
        elif kind == "toss":
            from cricket_captain.tournament import toss_choice
            choice = toss_choice(ctx["cup"].conditions(ctx["fixture"]))
            self.examples.append(self.example(messages, json.dumps({"choice": choice}),
                                              {"kind": kind, "fixture": ctx["fixture"].id, "source": "rules"}))
        elif self.rng.random() < SAMPLE:
            m = ctx["match"]
            snap = m.clone()
            tag = f"sft:{self.cup_seed}:{self.count}"
            target, info = label(snap, kind, tag)
            inn = m.inn
            self.examples.append(self.example(messages, reply_for(kind, target, snap), {
                "kind": kind, "innings": inn.number, "over": inn.over_number, "ball": inn.legal,
                "score": [inn.runs, inn.wickets], "target_runs": inn.target, **info}))
        return self.act(messages, ctx)

    def example(self, messages, reply, meta):
        return {"prompt": [dict(m) for m in messages] + [{"role": "assistant", "content": reply}],
                "meta": {"cup_seed": self.cup_seed, "behaviour": self.behaviour, **meta}}


def worker(args):
    seeds = args
    out = []
    for s in seeds:
        rng = random.Random(f"sft:{s}")
        examples = []
        pol = Collector(behaviour_for(s), rng, examples, s)
        L.run_cups(pol, cups=1, seed=s)
        out.extend(examples)
    return out


def main():
    ap = argparse.ArgumentParser(description="Generate SFT data from labelled match moments")
    ap.add_argument("--cups", type=int, default=150)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--seed0", type=int, default=SEED0, help="first cup seed (keep clear of evaluation seeds)")
    a = ap.parse_args()
    from cricket_captain.tournament import cup_model
    cup_model()
    if 1000 <= a.seed0 < 2000 or a.seed0 + a.cups > 3000:
        ap.error("training seeds must stay within 2000-2999 (evaluation uses 1000-1999 and 5000+, RL 3000+)")
    seeds = list(range(a.seed0, a.seed0 + a.cups))
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with mp.get_context("fork").Pool(a.workers) as pool:
        if a.workers > 1:
            parts = []
            for i, part in enumerate(pool.imap(worker, [[s] for s in seeds], chunksize=1), 1):
                parts.append(part)
                print(f"cup {i}/{len(seeds)} done, {round(time.time() - t0)} s", flush=True)
        else:
            parts = [worker(seeds)]
    examples = [e for part in parts for e in part]
    split = {"train": [], "dev": []}
    for e in examples:
        split["dev" if (e["meta"]["cup_seed"] // 10) % DEV_EVERY == 0 else "train"].append(e)
    for name, rows in split.items():
        with open(out / f"{name}.jsonl", "w") as f:
            for e in rows:
                f.write(json.dumps({"prompt": e["prompt"]}) + "\n")
        records.write_jsonl_gz(out / f"labels_{name}.jsonl.gz", [e["meta"] for e in rows])
    summary = {"created_at": records.now(), "cups": a.cups, "seeds": [seeds[0], seeds[-1]],
               "dev_rule": "cups whose seed // 10 is divisible by 10 (seeds 2000-2009, 2100-2109, ...)", "examples": {k: len(v) for k, v in split.items()},
               "sample_rate": SAMPLE, "rank_rollouts": RANK, "confirm_rollouts": CONFIRM,
               "label_rule": f"best candidate if gain over the AI captain's call > max({MIN_GAIN}, {GAIN_SE} SE), else the AI captain's call",
               "code": records.code_version(), "simulator_version": records.simulator_version(),
               "seconds": round(time.time() - t0)}
    by = {}
    for e in examples:
        k = (e["meta"]["kind"], e["meta"]["source"])
        by[f"{k[0]}:{k[1]}"] = by.get(f"{k[0]}:{k[1]}", 0) + 1
    summary["by_kind_and_source"] = by
    json.dump(summary, open(out / "summary.json", "w"), indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
