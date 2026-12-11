"""One-command sealed World Cup evaluator for reproducing Captain's Call results.

Evaluates a served OpenAI-compatible model (or deterministic `rules` baseline) across
one or more T20 World Cup squads on identical synced ball-by-ball dice:

    # Against a running vLLM server (e.g., serving openai/gpt-oss-20b or merged checkpoint):
    python3 -m cricket_captain.eval_sealed --model karthickpdy/cricket-captain-gptoss-20b-exit-grpo \
        --base-url http://localhost:8000/v1 --seed 6200 --cups 100 --humans IND,SA,AUS

    # Deterministic rules baseline (no GPU / server needed):
    python3 -m cricket_captain.eval_sealed --policy rules --seed 6200 --cups 100 --humans IND,SA,AUS
"""

import argparse
import concurrent.futures
import json
import pathlib
import tempfile

from cricket_captain import llm_captain as L


def _run_one_cup(args_tuple):
    policy_kind, model, base_url, key_env, effort, temperature, seed, team, out_dir = args_tuple
    if policy_kind == "rules":
        pol = L.RulesPolicy()
    else:
        pol = L.ChatPolicy(
            model=model,
            base_url=base_url,
            key_env=key_env,
            reasoning_effort=effort,
            temperature=temperature,
        )
    res, _ = L.run_cups(
        pol,
        cups=1,
        seed=seed,
        human=team,
        win_chance=0,
        out_dir=out_dir,
    )
    return team, seed, res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--policy", choices=("chat", "rules"), default="chat")
    ap.add_argument("--model", default="karthickpdy/cricket-captain-gptoss-20b-exit-grpo")
    ap.add_argument("--base-url", default="http://localhost:8000/v1")
    ap.add_argument("--key-env", default="NO_KEY")
    ap.add_argument("--effort", default="", help="reasoning effort ('low' for base gpt-oss-20b, '' for fine-tuned)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=6200)
    ap.add_argument("--cups", type=int, default=100)
    ap.add_argument("--humans", default="IND,SA,AUS")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out-json", type=pathlib.Path, default=None)
    args = ap.parse_args(argv)

    teams = [t.strip() for t in args.humans.split(",") if t.strip()]
    seeds = list(range(args.seed, args.seed + args.cups))

    with tempfile.TemporaryDirectory() as tmp:
        jobs = [
            (args.policy, args.model, args.base_url, args.key_env, args.effort,
             args.temperature, s, t, None)
            for t in teams for s in seeds
        ]
        by_team = {t: {"cups": 0, "cup_wins": 0, "matches": 0, "matches_won": 0, "decisions": 0, "invalid": 0}
                   for t in teams}
        workers = max(1, min(args.workers, len(jobs)))
        if workers == 1 or args.policy == "rules":
            results = [_run_one_cup(j) for j in jobs]
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(_run_one_cup, jobs))

        for team, _seed, res in results:
            bt = by_team[team]
            bt["cups"] += res["cups"]
            bt["cup_wins"] += res["cup_wins"]
            bt["matches"] += res["matches"]
            bt["matches_won"] += round(res["match_win_rate"] * res["matches"])
            bt["decisions"] += sum(res["decisions"].values())
            bt["invalid"] += sum(res["invalid"].values())

    tot_c = sum(v["cups"] for v in by_team.values())
    tot_cw = sum(v["cup_wins"] for v in by_team.values())
    tot_m = sum(v["matches"] for v in by_team.values())
    tot_mw = sum(v["matches_won"] for v in by_team.values())
    tot_d = sum(v["decisions"] for v in by_team.values())
    tot_inv = sum(v["invalid"] for v in by_team.values())
    lo, hi = L.wilson(tot_cw, tot_c)

    summary = {
        "model": args.model if args.policy == "chat" else "rules",
        "seed_range": [args.seed, args.seed + args.cups - 1],
        "humans": teams,
        "pooled": {
            "cups": tot_c,
            "cup_wins": tot_cw,
            "cup_win_rate": round(tot_cw / max(1, tot_c), 4),
            "cup_win_ci95": [round(lo, 4), round(hi, 4)],
            "matches": tot_m,
            "matches_won": tot_mw,
            "match_win_rate": round(tot_mw / max(1, tot_m), 4),
            "invalid_rate": round(tot_inv / max(1, tot_d), 4),
        },
        "by_team": {
            t: {
                **v,
                "cup_win_rate": round(v["cup_wins"] / max(1, v["cups"]), 4),
                "match_win_rate": round(v["matches_won"] / max(1, v["matches"]), 4),
                "invalid_rate": round(v["invalid"] / max(1, v["decisions"]), 4),
            }
            for t, v in by_team.items()
        },
    }
    print(json.dumps(summary, indent=2))
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
