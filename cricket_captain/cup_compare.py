"""Compare captains that played the same World Cups (same seeds, synced dice): cups won, India's matches
won, and paired per-cup differences against a reference captain with bootstrap 95% intervals.

    python3 -m cricket_captain.cup_compare cricket_captain/results/cups/cups300 --ref gpt-oss-20b-base

Reads every <captain>.json written by train/modal_eval.py::cups_main, and every run folder (manifest.json +
cups.jsonl, e.g. the rules captain's) in the directory."""
import argparse
import json
import pathlib
import random

from cricket_captain.llm_captain import wilson


def _from_run_folder(folder):
    """Per-cup rows from a run folder's cups.jsonl (human side's matches, wins, champion)."""
    man = json.load(open(folder / "manifest.json"))
    team = man["captain"].get("team", "IND")
    rows = []
    for line in open(folder / "cups.jsonl"):
        cup = json.loads(line)
        ours = [m for m in cup["matches"].values() if m["human"]]
        rows.append({"seed": cup["seed"], "cup_win": int(cup["champion"] == team), "matches": len(ours),
                     "won": sum(m["winner"] == team for m in ours)})
    label = man["captain"]["label"]
    return ("AI captain (rules)" if "RulesPolicy" in label else label), rows, man["summary"].get("invalid_rate", 0.0)


def _from_cup_folders(captain_dir):
    """Per-cup rows from a captain's one-cup run folders (cup<seed>/, as the Modal cups job leaves them)."""
    rows, decisions, invalid = [], 0, 0
    for folder in sorted(captain_dir.glob("cup*/")):
        if (folder / "manifest.json").exists():
            rows += _from_run_folder(folder)[1]
            s = json.load(open(folder / "manifest.json"))["summary"]
            decisions += sum(s["decisions"].values())
            invalid += sum(s["invalid"].values())
    return rows, invalid / max(1, decisions)


def load(directory):
    """Captains from <captain>.json summaries, run folders, and directories of one-cup run folders."""
    captains = {}
    for path in sorted(directory.glob("*.json")):
        s = json.load(open(path))
        captains[s["captain"]] = (s["per_cup"], s["invalid_rate"])
    for p in sorted(p for p in directory.iterdir() if p.is_dir()):
        if (p / "cups.jsonl").exists():
            label, rows, invalid = _from_run_folder(p)
            captains[label] = (rows, invalid)
        elif any(p.glob("cup*/cups.jsonl")):
            captains[p.name] = _from_cup_folders(p)
    return captains


def paired(a, b, key, n_boot=10000, rng=random.Random(0)):
    """Mean of a[key] - b[key] over the seeds both played, with a bootstrap 95% interval."""
    bs = {r["seed"]: r for r in b}
    d = [r[key] - bs[r["seed"]][key] for r in a if r["seed"] in bs]
    if not d:
        return None
    boots = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(n_boot))
    return sum(d) / len(d), boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)], len(d)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("directory", type=pathlib.Path)
    ap.add_argument("--ref", help="captain the others are compared with, cup by cup")
    a = ap.parse_args()
    captains = load(a.directory)
    print(f"{'captain':28} {'cups won':>16} {'India matches won':>26} {'invalid':>8}")
    for name, (rows, invalid) in captains.items():
        cw, n = sum(r["cup_win"] for r in rows), len(rows)
        mw, mp = sum(r["won"] for r in rows), sum(r["matches"] for r in rows)
        lo, hi = wilson(cw, n)
        mlo, mhi = wilson(mw, mp)
        print(f"{name:28} {cw:>4}/{n:<4} {cw / n:5.1%} [{lo:.0%}-{hi:.0%}]  {mw:>4}/{mp:<4} {mw / mp:5.1%} "
              f"[{mlo:.0%}-{mhi:.0%}] {invalid:8.1%}")
    if a.ref:
        ref = captains[a.ref][0]
        print(f"\npaired with {a.ref}, same cups (mean difference per cup, bootstrap 95% interval):")
        for name, (rows, _) in captains.items():
            if name == a.ref:
                continue
            cw, mw = paired(rows, ref, "cup_win"), paired(rows, ref, "won")
            if cw is None or mw is None:
                continue
            print(f"{name:28} cup wins {cw[0]:+.3f} [{cw[1]:+.3f}, {cw[2]:+.3f}]   "
                  f"matches won {mw[0]:+.3f} [{mw[1]:+.3f}, {mw[2]:+.3f}]   (n {cw[3]} cups)")


if __name__ == "__main__":
    main()
