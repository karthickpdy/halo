"""Decision quality: how much win chance each recorded in-match call gave away.

For every bowling, batting and new-batter decision in a recorded run:

1. Rebuild the exact moment by replaying the run's replies (the prompt is checked, so the
   state is the one the captain saw).
2. Candidates: the action actually taken (the fallback when the reply was unusable), the AI
   captain's action at that moment, and one-at-a-time variations (every legal bowler with the
   chosen plan and field, then each plan and each field for the chosen bowler; each level for
   each batter with the partner held; each waiting batter at the chosen level and the chosen
   batter at each level).
3. Rank the candidates on RANK synced rollouts each (the rest of the match played by the AI
   captain for both sides), then re-measure the actual action, the AI captain's and the
   best-ranked candidate on CONFIRM fresh synced rollouts.

Per decision: regret = best - actual (win-chance points given away against the best
candidate) and advantage = actual - AI captain. Both are paired on the same luck. The value of
a call is "this call, then the AI captain plays on": a one-step measure of the call itself.
XI and toss decisions are not measured here.

    python3 -m cricket_captain.decision_quality --tags oss20b gemma4 --workers 8
"""

import argparse
import gzip
import json
import math
import multiprocessing as mp
import pathlib
import time

from cricket_captain import llm_captain as L
from cricket_captain import mechanics as mx
from cricket_captain.engine import DefaultCaptain

RESULTS = pathlib.Path(__file__).resolve().parent / "results"
RANK, CONFIRM = 40, 150
HUMAN = "IND"
SEED, CUPS = 1000, 3


# ---------- capturing the moment of each decision ----------

class Capture(L.ReplayPolicy):
    """Replays a trace and keeps a snapshot of the match at each in-match decision."""

    def __init__(self, records, keep=None):
        super().__init__(records)
        self.snaps = {}
        self.keep = keep

    def __call__(self, messages, ctx):
        i = self.i
        reply = super().__call__(messages, ctx)
        if ctx["kind"] in ("bowling", "batting", "new_batter") and (self.keep is None or self.keep(i)):
            self.snaps[i] = ctx["match"].clone()
        return reply


def records_for(tag):
    """Recorded decisions of a model run, or a fresh run of the rules/random references."""
    if tag in ("rules", "random"):
        pol = L.RulesPolicy() if tag == "rules" else L.RandomPolicy(1)
        return L.run_cups(pol, CUPS, SEED)[1]
    with gzip.open(RESULTS / "baseline" / f"{tag}_trace.jsonl.gz", "rt") as f:
        return [json.loads(line) for line in f]


# ---------- actions ----------

def key_of(kind, action):
    if kind == "bowling":
        return ("bowling", action["bowler"], action["plan"], action["field"])
    if kind == "batting":
        return ("batting", tuple(sorted(action["aggression"].items())))
    return ("new_batter", action["batter"], action["aggression"])


def apply(c, key):
    if key[0] == "bowling":
        c.decide("bowling", bowler=key[1], plan=key[2], field=key[3])
    elif key[0] == "batting":
        c.decide("batting", aggression=dict(key[1]))
    else:
        c.decide("new_batter", batter=key[1], aggression=key[2])


def rules_action(snap, kind):
    cap = DefaultCaptain()
    if kind == "bowling":
        b, p, f = cap.bowling(snap)
        return ("bowling", b, p, f)
    if kind == "batting":
        return ("batting", tuple(sorted(cap.batting(snap).items())))
    b, lv = cap.new_batter(snap)
    return ("new_batter", b, lv)


def actual_action(rec, snap):
    """What was played: the parsed action, or the AI captain's fallback for an unusable reply."""
    return key_of(rec["kind"], rec["action"]) if rec.get("valid") else rules_action(snap, rec["kind"])


def candidates(snap, kind, actual, rules):
    inn = snap.inn
    out = [actual, rules]
    if kind == "bowling":
        _, bowler, plan, field = actual
        out += [("bowling", b, plan, field) for b in inn.legal_bowlers()]
        out += [("bowling", bowler, p, field) for p in mx.PLANS]
        out += [("bowling", bowler, plan, f) for f in mx.FIELDS]
    elif kind == "batting":
        levels = dict(actual[1])
        for b in levels:
            for lv in mx.AGGRESSION:
                out.append(("batting", tuple(sorted({**levels, b: lv}.items()))))
    else:
        _, batter, level = actual
        out += [("new_batter", b, level) for b in inn.yet_to_bat]
        out += [("new_batter", batter, lv) for lv in mx.AGGRESSION]
    return list(dict.fromkeys(out))


def outcomes(snap, key, n, tag):
    wins = []
    for i in range(n):
        c = snap.clone(seed=f"dq:{tag}:{i}", synced=True)
        apply(c, key)
        teams = list(c.teams)
        c.play({t: DefaultCaptain() for t in teams})
        wins.append(1.0 if c.winner == HUMAN else (0.5 if c.winner == "tie" else 0.0))
    return wins


def paired(a, b):
    d = [x - y for x, y in zip(a, b)]
    m = sum(d) / len(d)
    v = sum((x - m) ** 2 for x in d) / max(1, len(d) - 1)
    return m, math.sqrt(v / len(d))


def judge(rec, snap):
    kind = rec["kind"]
    actual, rules = actual_action(rec, snap), rules_action(snap, kind)
    cands = candidates(snap, kind, actual, rules)
    where = f"{rec['cup_seed']}:{rec['fixture']}:{rec['innings']}:{rec['ball']}:{rec['seq']}"
    ranked = {k: sum(outcomes(snap, k, RANK, f"rank:{where}")) / RANK for k in cands}
    best = max(cands, key=lambda k: ranked[k])
    keys = list(dict.fromkeys([actual, rules, best]))
    conf = {k: outcomes(snap, k, CONFIRM, f"confirm:{where}") for k in keys}
    regret, regret_se = paired(conf[best], conf[actual])
    adv, adv_se = paired(conf[actual], conf[rules])
    mean = lambda k: sum(conf[k]) / CONFIRM
    return {"seq": rec["seq"], "cup_seed": rec["cup_seed"], "fixture": rec["fixture"], "kind": kind,
            "innings": rec["innings"], "over": rec["over"], "valid": bool(rec.get("valid")),
            "actual": list(actual), "rules": list(rules), "best": list(best), "n_candidates": len(cands),
            "value_actual": round(mean(actual), 4), "value_rules": round(mean(rules), 4),
            "value_best": round(mean(best), 4), "regret": round(regret, 4), "regret_se": round(regret_se, 4),
            "advantage": round(adv, 4), "advantage_se": round(adv_se, 4),
            "same_as_rules": actual == rules}


def worker(args):
    tag, w, W = args
    records = records_for(tag)
    cap = Capture(records, keep=lambda i: i % W == w)
    L.run_cups(cap, CUPS, SEED)
    return [judge(records[i], snap) for i, snap in sorted(cap.snaps.items())]


def summarize(tag, rows):
    n = len(rows)
    live = [r for r in rows if 0.02 < r["value_actual"] < 0.98 or 0.02 < r["value_best"] < 0.98]

    def stat(xs):
        if not xs:
            return {"mean": None, "se": None, "n": 0}
        m = sum(xs) / len(xs)
        se = math.sqrt(sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1) / len(xs))
        return {"mean": round(100 * m, 2), "se": round(100 * se, 2), "n": len(xs)}

    by_kind = {k: {"regret": stat([r["regret"] for r in live if r["kind"] == k]),
                   "advantage": stat([r["advantage"] for r in live if r["kind"] == k])}
               for k in ("bowling", "batting", "new_batter")}
    matches = {(r["cup_seed"], r["fixture"]) for r in rows}
    return {"tag": tag, "decisions": n, "live_decisions": len(live), "matches": len(matches),
            "regret_points": stat([r["regret"] for r in live]),
            "advantage_points": stat([r["advantage"] for r in live]),
            "regret_per_match_points": round(100 * sum(r["regret"] for r in live) / max(1, len(matches)), 1),
            "advantage_per_match_points": round(100 * sum(r["advantage"] for r in live) / max(1, len(matches)), 1),
            "costly_share": round(sum(r["regret"] > max(0.02, 2 * r["regret_se"]) for r in live) / max(1, len(live)), 3),
            "same_as_rules_share": round(sum(r["same_as_rules"] for r in live) / max(1, len(live)), 3),
            "by_kind": by_kind, "rank_rollouts": RANK, "confirm_rollouts": CONFIRM}


def main():
    ap = argparse.ArgumentParser(description="Decision quality of recorded runs")
    ap.add_argument("--tags", nargs="+", default=["rules", "random", "oss20b", "oss120b", "gemma4", "qwen35_9b",
                                                   "inkling2s", "luna"])
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    out = RESULTS / "decision_quality"
    out.mkdir(parents=True, exist_ok=True)
    from cricket_captain.tournament import cup_model
    cup_model()                                  # fit once, before the workers fork
    ctx = mp.get_context("fork")
    for tag in a.tags:
        t0 = time.time()
        with ctx.Pool(a.workers) as pool:
            parts = pool.map(worker, [(tag, w, a.workers) for w in range(a.workers)])
        rows = sorted((r for part in parts for r in part), key=lambda r: r["seq"])
        with gzip.open(out / f"{tag}_decisions.jsonl.gz", "wt") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        s = summarize(tag, rows)
        s["seconds"] = round(time.time() - t0)
        json.dump(s, open(out / f"{tag}_summary.json", "w"), indent=2)
        print(f"{tag}: {s['live_decisions']} live decisions, regret {s['regret_points']['mean']} "
              f"+- {s['regret_points']['se']} pts, advantage over rules {s['advantage_points']['mean']} "
              f"+- {s['advantage_points']['se']} pts ({s['seconds']}s)", flush=True)


if __name__ == "__main__":
    main()
