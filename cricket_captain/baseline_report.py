"""Before-training report: every captain on the same World Cups, from the recorded traces.

    python3 -m cricket_captain.baseline_report          # prints the markdown tables

Reads results/baseline/<tag>_summary.json and <tag>_trace.jsonl.gz (written by the sweep and
checked by replay), and plays the rules captain and random answers on the same seeds as
references. No model calls.
"""

import collections
import gzip
import json
import math
import pathlib

from cricket_captain import llm_captain as L

HERE = pathlib.Path(__file__).resolve().parent / "results" / "baseline"
MODELS = [  # tag, name, thinking, OpenRouter price per million tokens (in, out) on 2026-12-09
    ("oss20b", "gpt-oss-20b", "low", 0.03, 0.13),
    ("oss120b", "gpt-oss-120b", "low", 0.09, 0.36),
    ("gemma4", "Gemma 4 26B-A4B", "off", 0.09, 0.27),
    ("qwen35_9b", "Qwen3.5-9B", "off", 0.085, 0.125),
    ("inkling2s", "Inkling-2-Small", "low", 0.15, 0.50),
    ("luna", "GPT-5.6 Luna (reference, not trainable)", "low", 0.20, 1.20),
]
STAGES = ("Super 8", "Semi-final", "Final", "Champions")


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def style(trace):
    """How the captain plays, from its valid decisions."""
    C = collections.Counter
    v = [r for r in trace if r.get("valid")]
    agg = C(lv for r in v if r["kind"] == "batting" for lv in r["action"]["aggression"].values())
    fld = C(r["action"]["field"] for r in v if r["kind"] == "bowling")
    pl = C(r["action"]["plan"] for r in v if r["kind"] == "bowling")
    na, nb = sum(agg.values()) or 1, sum(fld.values()) or 1
    return {"attack": (agg["attack"] + agg["hit_out"]) / na, "defend": (agg["block"] + agg["rotate"]) / na,
            "hit_out": agg["hit_out"] / na, "attacking_field": fld["attacking"] / nb,
            "defensive_field": fld["defensive"] / nb, "non_mix": (nb - pl["mix"]) / nb}


def row(name, thinking, summary, trace, cost=None):
    played = summary["matches"]
    won = round(summary["match_win_rate"] * played)
    lo, hi = wilson(won, played)
    st = style(trace)
    stages = ", ".join(f"{summary['stage_reached'].get(s, 0)} {s.lower()}" for s in STAGES
                       if summary["stage_reached"].get(s))
    bad = summary.get("invalid_rate", 0)
    return (f"| {name} | {thinking} | {summary['cup_wins']}/{summary['cups']} | {stages} | {won}/{played} "
            f"({won / played:.0%}, {lo:.0%}-{hi:.0%}) | {bad:.1%} | {st['attack']:.0%} / {st['defend']:.0%} | "
            f"{st['attacking_field']:.0%} | {st['non_mix']:.0%} | {cost or '-'} |")


def invalid_breakdown(tag, trace):
    C = collections.Counter((r["kind"], (r.get("error") or r.get("call_error") or "")[:70])
                            for r in trace if not r.get("valid"))
    return "; ".join(f"{k}: {e} (x{n})" for (k, e), n in C.most_common(4)) or "none"


def main():
    seed, cups = 1000, 3
    print(f"Same {cups} World Cups for every captain (seeds {seed}-{seed + cups - 1}, synced dice).\n")
    print("| Captain | Thinking | Cups won | How far India got | India matches won (95% CI) | Invalid replies "
          "| Batting attack / defend | Attacking fields | Non-default plans | Cost |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    rules, rtr = L.run_cups(L.RulesPolicy(), cups, seed)
    print(row("AI captain (hand-written rules)", "-", rules, rtr))
    rnd, ntr = L.run_cups(L.RandomPolicy(1), cups, seed)
    print(row("Random legal answers", "-", rnd, ntr))
    notes = []
    for tag, name, thinking, pin, pout in MODELS:
        s = json.load(open(HERE / f"{tag}_summary.json"))
        with gzip.open(HERE / f"{tag}_trace.jsonl.gz", "rt") as f:
            tr = [json.loads(line) for line in f]
        u = s["usage"]
        cost = u["prompt_tokens"] / 1e6 * pin + u["completion_tokens"] / 1e6 * pout
        print(row(name, thinking, s, tr, f"${cost:.3f}"))
        notes.append(f"- {name}: {len(tr)} decisions, {u['prompt_tokens']:,} prompt and "
                     f"{u['completion_tokens']:,} completion tokens; invalid: {invalid_breakdown(tag, tr)}")
    print("\nPer model:\n" + "\n".join(notes))


if __name__ == "__main__":
    main()
