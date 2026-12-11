"""Expert Iteration (Search Distillation) data generator with unbiased cross-fitting.

Fixes all three issues diagnosed in sft_data.py:
  1. Stage-1 nomination via fast ValueModel V(s) (1-over synced rollouts) picks ONE
     candidate nominee instead of taking max() over 4 candidates on the confirmation
     batch (eliminates the multiple-testing winner's curse).
  2. Stage-2 confirmation measures ONLY (nominee vs anchor) on CONFIRM fresh synced
     full-match rollouts. Confirmed winners become "search" labels; agreed/near-tied
     calls become "anchor" rows; unresolved ambiguous calls are dropped (no blind
     "default to rules" tethering).
  3. Built-in deterministic deduplication and dev/eval exclusion, plus multi-team
     support (default trains on 6 teams, holding out SA and AUS for fresh-team eval).

    python3 -m cricket_captain.exit_data --cups 120 --workers 8 --out cricket_captain/results/exit/round1
"""

import argparse
from collections import Counter, defaultdict
import gzip
import json
import multiprocessing as mp
import pathlib
import random
import time

from cricket_captain import decision_quality as DQ
from cricket_captain import llm_captain as L
from cricket_captain import mechanics as mx
from cricket_captain import records
from cricket_captain import sft_data as SD
from cricket_captain.engine import DefaultCaptain
from cricket_captain.value_model import ValueModel, fit_value_model

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "results" / "exit" / "round1"
DEFAULT_TEAMS = ("IND", "ENG", "WI", "BAN", "AFG", "USA")   # SA and AUS held out for fresh-team eval
SEED0 = 2000
DEV_EVERY = 10
SAMPLE = 0.40
RANK_V = 24            # 1-over synced rollouts -> V(s') for Stage-1 nomination
CONFIRM = 250          # fresh full-match synced rollouts for Stage-2 single-nominee confirmation
MIN_GAIN = 0.015       # 1.5 win-probability points minimum confirmed gain
GAIN_SE = 1.8          # single-nominee one-sided z threshold (~3.6% false positive under null)
ANCHOR_TOL = 0.005     # if nominee gains < 0.5 pts, anchor is confirmed good; otherwise drop ambiguous tie


def _eval_v(snap, team, kind, key, vmodel, n, tag):
    tot = 0.0
    caps = {t: DefaultCaptain() for t in snap.teams}
    for i in range(n):
        c = snap.clone(seed=f"ev:{tag}:{i}", synced=True)
        DQ.apply(c, key)
        c.play(caps, stop_at_over_end=True)
        if kind == "new_batter" and not c.result and c.inn.legal - snap.inn.legal < 4:
            c.play(caps, stop_at_over_end=True)
        tot += vmodel.predict(c, team)
    return tot / n


def nominate(snap, team, kind, anchor, vmodel, tag, rank_v=RANK_V):
    """Stage-1: use fast 1-over V(s') rollouts to pick ONE candidate nominee."""
    inn = snap.inn
    if kind == "bowling":
        st_card = inn.cards.get(inn.striker)
        st_balls = st_card.balls if st_card else 0
        st_tail = inn.batting.roles.get(inn.striker) == "tail"
        probe_pf = ("stumps", "attacking") if (st_tail or st_balls < 6) else (
            ("wide", "defensive") if inn.phase == 2 else ("mix", "balanced"))
        s1 = {("bowling", b, probe_pf[0], probe_pf[1]): _eval_v(
            snap, team, kind, ("bowling", b, probe_pf[0], probe_pf[1]), vmodel, rank_v, f"{tag}:b1")
            for b in inn.legal_bowlers()}
        top_b = [k[1] for k in sorted(s1, key=lambda x: -s1[x])[:2]]
        if anchor[1] not in top_b:
            top_b.append(anchor[1])
        cands = [("bowling", b, p, f) for b in top_b for p in mx.PLANS for f in mx.FIELDS]
        scores = {k: _eval_v(snap, team, kind, k, vmodel, rank_v, f"{tag}:b2") for k in cands}
    elif kind == "batting":
        crease = [b for b in (inn.striker, inn.non_striker) if b]
        cur = dict(anchor[1])
        scores = {}
        for b in crease:
            step_cands = [("batting", tuple(sorted({**cur, b: lv}.items()))) for lv in mx.AGGRESSION]
            step_scores = {k: _eval_v(snap, team, kind, k, vmodel, rank_v, f"{tag}:bat:{b}") for k in step_cands}
            scores.update(step_scores)
            cur = dict(max(step_scores, key=step_scores.get)[1])
        if anchor not in scores:
            scores[anchor] = _eval_v(snap, team, kind, anchor, vmodel, rank_v, f"{tag}:bat:a")
    else:
        waiting = list(inn.yet_to_bat[:4])
        if anchor[1] not in waiting:
            waiting.append(anchor[1])
        s1 = {("new_batter", b, "balanced"): _eval_v(
            snap, team, kind, ("new_batter", b, "balanced"), vmodel, rank_v, f"{tag}:nb1")
            for b in waiting}
        best_b = max(s1, key=s1.get)[1]
        cands = [("new_batter", best_b, lv) for lv in mx.AGGRESSION]
        if anchor not in cands:
            cands.append(anchor)
        scores = {k: _eval_v(snap, team, kind, k, vmodel, rank_v, f"{tag}:nb2") for k in cands}
    best = max(scores, key=scores.get)
    dv = scores[best] - scores.get(anchor, _eval_v(snap, team, kind, anchor, vmodel, rank_v, f"{tag}:anc"))
    return best, dv, len(scores)


def _full_outcomes(snap, team, key, n, tag):
    wins = []
    caps = {t: DefaultCaptain() for t in snap.teams}
    for i in range(n):
        c = snap.clone(seed=f"ex:{tag}:{i}", synced=True)
        DQ.apply(c, key)
        c.play(caps)
        wins.append(1.0 if c.winner == team else (0.5 if c.winner == "tie" else 0.0))
    return wins


def classify_confirmation(nominee, anchor, gain, se, min_gain=MIN_GAIN, gain_se=GAIN_SE, anchor_tol=ANCHOR_TOL):
    """Cross-fitted gating rule: accept confirmed winner, keep clear agreement, drop unresolved ties."""
    if nominee == anchor:
        return anchor, "anchor"
    if gain > max(min_gain, gain_se * se):
        return nominee, "search"
    if gain <= anchor_tol:
        return anchor, "anchor"
    return None, "dropped"


def label_moment(snap, team, kind, vmodel, tag, anchor=None, rank_v=RANK_V, confirm=CONFIRM,
                 min_gain=MIN_GAIN, gain_se=GAIN_SE):
    anchor = anchor or DQ.rules_action(snap, kind)
    nominee, dv, n_cands = nominate(snap, team, kind, anchor, vmodel, tag, rank_v=rank_v)
    if nominee == anchor:
        return anchor, {"source": "anchor", "gain_over_anchor": 0.0, "gain_se": 0.0,
                        "dv_surrogate": round(dv, 4), "nominee": list(nominee), "anchor": list(anchor),
                        "n_candidates": n_cands}
    o_nom = _full_outcomes(snap, team, nominee, confirm, f"c:{tag}")
    o_anc = _full_outcomes(snap, team, anchor, confirm, f"c:{tag}")
    gain, se = DQ.paired(o_nom, o_anc)
    target, source = classify_confirmation(nominee, anchor, gain, se, min_gain=min_gain, gain_se=gain_se)
    return target, {
        "source": source,
        "gain_over_anchor": round(gain, 4),
        "gain_se": round(se, 4),
        "dv_surrogate": round(dv, 4),
        "value_nominee": round(sum(o_nom) / confirm, 4),
        "value_anchor": round(sum(o_anc) / confirm, 4),
        "nominee": list(nominee),
        "anchor": list(anchor),
        "n_candidates": n_cands,
    }


class ExitCollector:
    """Behaviour captain that records cross-fitted Expert Iteration examples."""
    name = "exit data collector"

    def __init__(self, team, behaviour, rng, examples, cup_seed, vmodel, sample_rate=SAMPLE,
                 rank_v=RANK_V, confirm=CONFIRM):
        self.team, self.behaviour, self.rng = team, behaviour, rng
        self.examples, self.cup_seed, self.vmodel = examples, cup_seed, vmodel
        self.sample_rate, self.rank_v, self.confirm = sample_rate, rank_v, confirm
        self.rules, self.random = L.RulesPolicy(), L.RandomPolicy(rng.randrange(1 << 30))
        self.count = 0

    def act(self, messages, ctx):
        if self.behaviour == "random" or (self.behaviour == "noisy" and self.rng.random() < 0.35):
            return self.random(messages, ctx)
        return self.rules(messages, ctx)

    def __call__(self, messages, ctx):
        kind = ctx["kind"]
        self.count += 1
        if kind == "xi":
            cup, fx = ctx["cup"], ctx["fixture"]
            xi = cup.real_xi(fx, self.team)
            self.examples.append(self._ex(messages, json.dumps({"xi": [ctx["names"].full[n] for n in xi]}),
                                          {"kind": kind, "fixture": fx.id, "source": "real_xi"}))
        elif kind == "toss":
            from cricket_captain.tournament import toss_choice
            choice = toss_choice(ctx["cup"].conditions(ctx["fixture"]))
            self.examples.append(self._ex(messages, json.dumps({"choice": choice}),
                                          {"kind": kind, "fixture": ctx["fixture"].id, "source": "anchor"}))
        elif self.rng.random() < self.sample_rate:
            m = ctx["match"]
            snap = m.clone()
            tag = f"ex:{self.team}:{self.cup_seed}:{self.count}"
            target, info = label_moment(snap, self.team, kind, self.vmodel, tag,
                                        rank_v=self.rank_v, confirm=self.confirm)
            if target is not None:
                inn = m.inn
                self.examples.append(self._ex(messages, SD.reply_for(kind, target, snap), {
                    "kind": kind, "innings": inn.number, "over": inn.over_number, "ball": inn.legal,
                    "score": [inn.runs, inn.wickets], "target_runs": inn.target, **info}))
        return self.act(messages, ctx)

    def _ex(self, messages, reply, meta):
        return {"prompt": [dict(m) for m in messages] + [{"role": "assistant", "content": reply}],
                "meta": {"cup_seed": self.cup_seed, "team": self.team, "behaviour": self.behaviour, **meta}}


_WORK = {}


def _worker(job):
    cup_seed, team = job
    cache_dir = _WORK.get("cache_dir")
    cache_file = cache_dir / f"cup_{cup_seed}_{team}.jsonl" if cache_dir else None
    if cache_file and cache_file.exists():
        return [json.loads(l) for l in open(cache_file)]
    rng = random.Random(f"exit:{team}:{cup_seed}")
    examples = []
    pol = ExitCollector(team, SD.behaviour_for(cup_seed), rng, examples, cup_seed, _WORK["vmodel"],
                        sample_rate=_WORK["sample_rate"], rank_v=_WORK["rank_v"], confirm=_WORK["confirm"])
    L.run_cups(pol, cups=1, seed=cup_seed, human=team)
    if cache_file:
        tmp = cache_file.with_suffix(".tmp")
        with open(tmp, "w") as f:
            for ex in examples:
                f.write(json.dumps(ex) + "\n")
        tmp.replace(cache_file)
    return examples


class TraceRelabeller(L.ReplayPolicy):
    """Replays a model's recorded cup and labels sampled positions using the model's own call as anchor."""

    def __init__(self, team, cup_seed, trace_records, rng, examples, vmodel, sample_rate=SAMPLE,
                 rank_v=RANK_V, confirm=CONFIRM):
        super().__init__(trace_records, strict=True)
        self.team, self.cup_seed, self.rng = team, cup_seed, rng
        self.examples, self.vmodel = examples, vmodel
        self.sample_rate, self.rank_v, self.confirm = sample_rate, rank_v, confirm

    def __call__(self, messages, ctx):
        rec = self.records[self.i]
        kind = ctx["kind"]
        if kind in ("bowling", "batting", "new_batter") and self.rng.random() < self.sample_rate:
            m = ctx["match"]
            snap = m.clone()
            anchor = DQ.actual_action(rec, snap)
            tag = f"exr2:{self.team}:{self.cup_seed}:{self.i}"
            target, info = label_moment(snap, self.team, kind, self.vmodel, tag, anchor=anchor,
                                        rank_v=self.rank_v, confirm=self.confirm)
            if target is not None:
                inn = m.inn
                self.examples.append({
                    "prompt": [dict(x) for x in messages] + [{"role": "assistant", "content": SD.reply_for(kind, target, snap)}],
                    "meta": {"cup_seed": self.cup_seed, "team": self.team, "behaviour": "on_policy",
                             "kind": kind, "innings": inn.number, "over": inn.over_number, "ball": inn.legal,
                             "score": [inn.runs, inn.wickets], "target_runs": inn.target,
                             "model_valid": bool(rec.get("valid")), **info},
                })
        elif kind in ("xi", "toss") and rec.get("valid"):
            self.examples.append({
                "prompt": [dict(x) for x in messages] + [{"role": "assistant", "content": rec["reply"]}],
                "meta": {"cup_seed": self.cup_seed, "team": self.team, "behaviour": "on_policy",
                         "kind": kind, "fixture": rec.get("fixture"), "source": "anchor"},
            })
        return super().__call__(messages, ctx)


def _trace_worker(cup_dir_str):
    cup_dir = pathlib.Path(cup_dir_str)
    man = json.load(open(cup_dir / "manifest.json"))
    team = man["captain"].get("team", "IND")
    cup_seed = int(man["seeds"][0])
    cache_dir = _WORK.get("cache_dir")
    cache_file = cache_dir / f"trace_{cup_seed}_{team}.jsonl" if cache_dir else None
    if cache_file and cache_file.exists():
        return [json.loads(l) for l in open(cache_file)]
    trace = L.load_decisions(cup_dir / "decisions.jsonl.gz")
    rng = random.Random(f"exitr2:{team}:{cup_seed}")
    examples = []
    pol = TraceRelabeller(team, cup_seed, trace, rng, examples, _WORK["vmodel"],
                          sample_rate=_WORK["sample_rate"], rank_v=_WORK["rank_v"], confirm=_WORK["confirm"])
    L.run_cups(pol, cups=1, seed=cup_seed, human=team)
    if cache_file:
        tmp = cache_file.with_suffix(".tmp")
        with open(tmp, "w") as f:
            for ex in examples:
                f.write(json.dumps(ex) + "\n")
        tmp.replace(cache_file)
    return examples


def _load_existing(folder):
    folder = pathlib.Path(folder)
    rows = [json.loads(l) for l in open(folder / "train.jsonl")]
    metas = [json.loads(l) for l in gzip.open(folder / "labels_train.jsonl.gz", "rt")]
    return [{"prompt": r["prompt"], "meta": m} for r, m in zip(rows, metas)]


def _user_text(prompt):
    return next(m["content"] for m in prompt if m["role"] == "user")


def dedup_and_mix(examples, exclude_prompts, search_share=0.60, seed=0):
    """Deterministically deduplicate by user prompt, drop excluded prompts, and balance search/anchor."""
    by_prompt = defaultdict(list)
    for ex in examples:
        u = _user_text(ex["prompt"])
        if u in exclude_prompts:
            continue
        by_prompt[u].append(ex)

    deduped = []
    conflicts = 0
    for group in by_prompt.values():
        votes = Counter(ex["prompt"][-1]["content"] for ex in group)
        if len(votes) > 1:
            conflicts += 1
        top = max(votes.values())
        tied = [r for r, c in votes.items() if c == top]
        if len(tied) == 1:
            pick = tied[0]
        else:
            # Prefer confirmed search with largest gain on ties
            ranked = sorted((ex for ex in group if ex["prompt"][-1]["content"] in tied),
                            key=lambda ex: (ex["meta"].get("source") == "search",
                                            float(ex["meta"].get("gain_over_anchor", 0.0))),
                            reverse=True)
            pick = ranked[0]["prompt"][-1]["content"]
        deduped.append(next(ex for ex in group if ex["prompt"][-1]["content"] == pick))

    search_rows = [ex for ex in deduped if ex["meta"].get("source") == "search"]
    pre_match = [ex for ex in deduped if ex["meta"].get("source") != "search" and ex["meta"].get("kind") in ("xi", "toss")]
    in_match_anchor = [ex for ex in deduped if ex["meta"].get("source") != "search" and ex["meta"].get("kind") not in ("xi", "toss")]
    rng = random.Random(seed)
    if search_rows and 0.0 < search_share < 1.0:
        need_in = min(len(in_match_anchor), round(len(search_rows) * (1.0 - search_share) / search_share))
        picked_anchor = pre_match + rng.sample(in_match_anchor, need_in)
        final = search_rows + picked_anchor
    else:
        final = list(deduped)
    rng.shuffle(final)
    in_match_final = [ex for ex in final if ex["meta"].get("kind") not in ("xi", "toss")]
    stats = {
        "raw_kept": len(examples),
        "after_dedup": len(deduped),
        "conflicts_resolved": conflicts,
        "search_rows": len(search_rows),
        "anchor_rows_available": len(in_match_anchor) + len(pre_match),
        "final_rows": len(final),
        "final_inmatch_search_share": round(sum(ex["meta"].get("source") == "search" for ex in in_match_final) / max(1, len(in_match_final)), 3),
    }
    return final, stats


def main():
    ap = argparse.ArgumentParser(description="Generate cross-fitted Expert Iteration SFT data")
    ap.add_argument("--cups", type=int, default=120, help="total cups distributed across --teams")
    ap.add_argument("--teams", nargs="+", default=list(DEFAULT_TEAMS))
    ap.add_argument("--seed0", type=int, default=SEED0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--sample-rate", type=float, default=SAMPLE)
    ap.add_argument("--rank-v", type=int, default=RANK_V)
    ap.add_argument("--confirm", type=int, default=CONFIRM)
    ap.add_argument("--search-share", type=float, default=0.60)
    ap.add_argument("--value-model", help="path to saved value_model.json (fits a fresh one if omitted)")
    ap.add_argument("--from-traces", help="Round-2 mode: directory containing cup<seed>/manifest.json + decisions.jsonl.gz")
    ap.add_argument("--retain-from", help="optional prior exit_data folder whose confirmed search/dev rows to retain")
    ap.add_argument("--retain-max", type=int, default=2000, help="max retained rows from --retain-from")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    from cricket_captain.tournament import cup_model
    model = cup_model()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.value_model and pathlib.Path(args.value_model).exists():
        vmodel = ValueModel.load(args.value_model, model=model)
    else:
        vmodel = fit_value_model(model=model)
        vmodel.save(out / "value_model.json")

    cache_dir = out / "raw_cups"
    cache_dir.mkdir(parents=True, exist_ok=True)
    _WORK.update(vmodel=vmodel, sample_rate=args.sample_rate, rank_v=args.rank_v,
                 confirm=args.confirm, cache_dir=cache_dir)
    t0 = time.time()
    if args.from_traces:
        trace_root = pathlib.Path(args.from_traces)
        cup_dirs = sorted(str(p.parent) for p in trace_root.rglob("manifest.json")
                          if (p.parent / "decisions.jsonl.gz").exists())
        if not cup_dirs:
            ap.error(f"no cup traces found under {trace_root}")
        print(f"relabeling {len(cup_dirs)} on-policy cups from {trace_root}", flush=True)
        if args.workers > 1:
            with mp.get_context("fork").Pool(args.workers) as pool:
                parts = []
                for i, part in enumerate(pool.imap(_trace_worker, cup_dirs, chunksize=1), 1):
                    parts.append(part)
                    if i % max(1, len(cup_dirs) // 10) == 0 or i == len(cup_dirs):
                        print(f"trace cup {i}/{len(cup_dirs)} done, {round(time.time() - t0)}s", flush=True)
        else:
            parts = [_trace_worker(d) for d in cup_dirs]
        jobs_n = len(cup_dirs)
    else:
        jobs = [(args.seed0 + i, args.teams[i % len(args.teams)]) for i in range(args.cups)]
        jobs_n = len(jobs)
        if args.workers > 1:
            with mp.get_context("fork").Pool(args.workers) as pool:
                parts = []
                for i, part in enumerate(pool.imap(_worker, jobs, chunksize=1), 1):
                    parts.append(part)
                    if i % max(1, len(jobs) // 10) == 0 or i == len(jobs):
                        print(f"cup {i}/{len(jobs)} done, {round(time.time() - t0)}s", flush=True)
        else:
            parts = [_worker(j) for j in jobs]

    all_ex = [ex for part in parts for ex in part]
    raw_train, raw_dev = [], []
    for ex in all_ex:
        if (ex["meta"]["cup_seed"] // 10) % DEV_EVERY == 0:
            raw_dev.append(ex)
        else:
            raw_train.append(ex)

    if args.retain_from:
        prev = _load_existing(args.retain_from)
        rng_ret = random.Random(7)
        if len(prev) > args.retain_max:
            prev = rng_ret.sample(prev, args.retain_max)
        raw_train.extend(prev)
        prev_dev_path = pathlib.Path(args.retain_from) / "dev.jsonl"
        if not raw_dev and prev_dev_path.exists():
            prev_dev_meta = [json.loads(l) for l in gzip.open(pathlib.Path(args.retain_from) / "labels_dev.jsonl.gz", "rt")]
            raw_dev = [{"prompt": json.loads(l)["prompt"], "meta": m}
                       for l, m in zip(open(prev_dev_path), prev_dev_meta)]

    eval_prompts = set()
    eval_file = HERE / "results" / "eval" / "moments.jsonl"
    if eval_file.exists():
        with open(eval_file) as f:
            eval_prompts = {_user_text(json.loads(l)["messages"]) for l in f}

    dev_rows, dev_stats = dedup_and_mix(raw_dev, eval_prompts, search_share=1.0, seed=1)
    dev_prompts = {_user_text(ex["prompt"]) for ex in dev_rows}
    train_rows, train_stats = dedup_and_mix(raw_train, eval_prompts | dev_prompts,
                                            search_share=args.search_share, seed=0)

    for split_name, rows in (("train", train_rows), ("dev", dev_rows)):
        with open(out / f"{split_name}.jsonl", "w") as f:
            for ex in rows:
                f.write(json.dumps({"prompt": ex["prompt"]}) + "\n")
        records.write_jsonl_gz(out / f"labels_{split_name}.jsonl.gz", [ex["meta"] for ex in rows])

    by_ks = Counter((ex["meta"]["kind"], ex["meta"]["source"]) for ex in train_rows)
    search_gains = [float(ex["meta"]["gain_over_anchor"]) for ex in train_rows if ex["meta"].get("source") == "search"]
    summary = {
        "created_at": records.now(),
        "mode": "from_traces" if args.from_traces else "fresh_cups",
        "cups": jobs_n,
        "teams": args.teams if not args.from_traces else sorted({ex["meta"]["team"] for ex in all_ex}),
        "seeds": [args.seed0, args.seed0 + args.cups - 1] if not args.from_traces else "from_traces",
        "sample_rate": args.sample_rate,
        "rank_v": args.rank_v,
        "confirm_rollouts": args.confirm,
        "label_rule": f"single V(s) nominee confirmed on {args.confirm} fresh full-match rollouts: search if gain > max({MIN_GAIN}, {GAIN_SE} SE), anchor if <= {ANCHOR_TOL}, else drop",
        "value_model_meta": vmodel.meta,
        "train_stats": train_stats,
        "dev_stats": dev_stats,
        "train_by_kind_source": {f"{k}:{s}": v for (k, s), v in sorted(by_ks.items())},
        "train_search_gain_mean": round(sum(search_gains) / len(search_gains), 4) if search_gains else None,
        "code": records.code_version(),
        "simulator_version": records.simulator_version(),
        "seconds": round(time.time() - t0, 1),
    }
    with open(out / "summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
