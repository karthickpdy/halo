"""Search captain: at every India in-match decision, rank every candidate call on A synced playouts
(AI captain plays on) and play the best; XI and toss as the AI captain. Plays whole cups, so the
result is paired with every other captain on the same seeds.

    python3 oracle_captain.py --seed 6000 --cups 24 --playouts 100 --workers 8 --out DIR
"""
import argparse, json, multiprocessing as mp, pathlib, sys, time
sys.path.insert(0, ".")
from cricket_captain import decision_quality as DQ, llm_captain as L, sft_data as S


class SearchCaptain:
    name = "search captain"

    def __init__(self, seed, playouts):
        self.rules, self.seed, self.A, self.n, self.moves, self.departures = L.RulesPolicy(), seed, playouts, 0, 0, 0

    def __call__(self, messages, ctx):
        self.n += 1
        kind = ctx["kind"]
        if kind not in ("bowling", "batting", "new_batter"):
            return self.rules(messages, ctx)
        snap = ctx["match"].clone()
        rules = DQ.rules_action(snap, kind)
        cands = DQ.candidates(snap, kind, rules, rules)
        tag = f"search-captain:{self.seed}:{self.n}"
        value = {k: sum(DQ.outcomes(snap, k, self.A, tag)) for k in cands}
        best = max(cands, key=lambda k: (value[k], k == rules))      # ties go to the rules call
        self.moves += 1
        self.departures += best != rules
        return S.reply_for(kind, best, snap)


def worker(args):
    seed, playouts, out = args
    t0 = time.time()
    cap = SearchCaptain(seed, playouts)
    summary, _ = L.run_cups(cap, cups=1, seed=seed, out_dir=f"{out}/cup{seed}", label="search-captain")
    return {"seed": seed, "summary": summary, "moves": cap.moves, "departures": cap.departures, "seconds": round(time.time() - t0)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=6000)
    ap.add_argument("--cups", type=int, default=24)
    ap.add_argument("--playouts", type=int, default=100)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from cricket_captain.tournament import cup_model
    cup_model()
    jobs = [(a.seed + i, a.playouts, a.out) for i in range(a.cups)]
    pathlib.Path(a.out).mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(a.workers) as pool, open(f"{a.out}/progress.jsonl", "w") as f:
        for i, r in enumerate(pool.imap_unordered(worker, jobs), 1):
            f.write(json.dumps(r, default=str) + "\n")
            f.flush()
            print(f"cup {i}/{a.cups} seed {r['seed']}: {r['departures']}/{r['moves']} departures, {r['seconds']} s", flush=True)
