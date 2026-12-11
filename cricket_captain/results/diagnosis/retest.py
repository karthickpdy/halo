"""Diagnosis: are the search labels real, and how much room is there above the rules?

Positions: rules-captain cups on unused seeds (2600+), in-match India decisions sampled at random.
At each position:
  claimed  the SFT labeller exactly as in training (sft_data.label): its label and claimed gain
  retest   the label v the rules call on N fresh synced playouts (independent seed namespace)
  oracle   every candidate (decision_quality.candidates) ranked on A playouts; the top one v rules
           re-measured on N fresh playouts (cross-fitted, so no selection bias)
Run from the halo-private root: python3 retest.py --cups 40 --rate 0.06 --workers 8 --out out.jsonl
"""
import argparse, json, multiprocessing as mp, random, sys, time
sys.path.insert(0, ".")
from cricket_captain import decision_quality as DQ, llm_captain as L, sft_data as S

N, A = 1000, 300


class Sampler:
    name = "rules sampler"

    def __init__(self, seed, rate, rows):
        self.rules, self.rng, self.rate, self.rows, self.seed, self.n = L.RulesPolicy(), random.Random(f"retest:{seed}"), rate, rows, seed, 0

    def __call__(self, messages, ctx):
        self.n += 1
        if ctx["kind"] in ("bowling", "batting", "new_batter") and self.rng.random() < self.rate:
            snap, kind, tag = ctx["match"].clone(), ctx["kind"], f"{self.seed}:{self.n}"
            t0 = time.time()
            target, info = S.label(snap, kind, f"sft-like:{tag}")
            rules = DQ.rules_action(snap, kind)
            r_out = DQ.outcomes(snap, rules, N, f"retest:{tag}")
            row = {"cup": self.seed, "n": self.n, "kind": kind, "source": info["source"],
                   "claimed_gain": info["gain_over_rules"], "claimed_se": info["gain_se"],
                   "value_rules": sum(r_out) / N}
            if target != rules:
                g, se = DQ.paired(DQ.outcomes(snap, target, N, f"retest:{tag}"), r_out)
                row.update(retest_gain=g, retest_se=se)
            cands = DQ.candidates(snap, kind, rules, rules)
            rank = {k: sum(DQ.outcomes(snap, k, A, f"oracle-rank:{tag}")) / A for k in cands}
            best = max(cands, key=rank.get)
            row.update(n_cands=len(cands), rank_spread=max(rank.values()) - min(rank.values()),
                       oracle_is_rules=best == rules)
            if best != rules:
                g, se = DQ.paired(DQ.outcomes(snap, best, N, f"retest:{tag}"), r_out)
                row.update(oracle_gain=g, oracle_se=se)
            else:
                row.update(oracle_gain=0.0, oracle_se=0.0)
            row["seconds"] = round(time.time() - t0, 1)
            self.rows.append(row)
        return self.rules(messages, ctx)


def worker(args):
    seed, rate = args
    rows = []
    L.run_cups(Sampler(seed, rate, rows), cups=1, seed=seed)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cups", type=int, default=40)
    ap.add_argument("--rate", type=float, default=0.06)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from cricket_captain.tournament import cup_model
    cup_model()
    with mp.get_context("fork").Pool(a.workers) as pool, open(a.out, "w") as f:
        for i, rows in enumerate(pool.imap_unordered(worker, [(2600 + s, a.rate) for s in range(a.cups)]), 1):
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"cup {i}/{a.cups}: {len(rows)} positions", flush=True)
