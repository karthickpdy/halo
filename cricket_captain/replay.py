"""Replay a real match many times with its real decisions and compare with reality.

The first innings is simulated on its own. The second innings is simulated
against the REAL target (not the simulated first-innings score), so each innings
is judged on its own. Pass thresholds come from docs/simulator_design.md and
were fixed before the first run.

    python3 -m cricket_captain.replay 1254117 --n 2000
"""

import argparse
import json
import statistics

from cricket_captain import presets
from cricket_captain.ballmodel import phase_of

PHASES = ("powerplay", "middle", "death")


def phase_runs_real(inn_rec, overs):
    out = [0, 0, 0]
    for b in inn_rec.balls:
        out[phase_of(b.over, overs)] += b.batter_runs + b.extras
    return out


def phase_runs_sim(inn):
    out = [0, 0, 0]
    prev = 0
    for o in inn.overs_log:
        out[phase_of(o["over"] - 1, inn.overs)] += o["score"] - prev
        prev = o["score"]
    out[phase_of(max(inn.over_number - (inn.legal % 6 == 0), 0), inn.overs)] += inn.runs - prev
    return out


def percentile(values, x):
    """Mid-rank percentile of x among values (ties count half)."""
    below = sum(v < x for v in values)
    equal = sum(v == x for v in values)
    return 100.0 * (below + 0.5 * equal) / len(values)


def interval(values, lo=5, hi=95):
    s = sorted(values)
    return s[int(len(s) * lo / 100)], s[min(len(s) - 1, int(len(s) * hi / 100))]


def replay(match_id, n=2000, seed=0):
    _, _, rec = presets.build(match_id)
    real = rec.innings
    overs = [rec.overs, int(real[1].target_overs) if real[1].target_overs else rec.overs]
    target = real[1].target_runs or real[0].runs + 1
    totals = ([], [])
    wickets = ([], [])
    phases = ([[], [], []], [[], [], []])
    chase_wins = 0
    deviations = 0
    for i in range(n):
        match, caps, _ = presets.build(match_id, seed=seed * 1_000_003 + i)
        match.target_override = target
        match.play(caps)
        deviations += sum(c.deviations for c in caps.values())
        for j, inn in enumerate(match.innings):
            totals[j].append(inn.runs)
            wickets[j].append(inn.wickets)
            for ph, r in enumerate(phase_runs_sim(inn)):
                phases[j][ph].append(r)
        chase_wins += match.winner == match.innings[1].batting.short
    report = {"match": rec.title(), "real": presets.describe(rec), "n": n,
              "script_deviations_per_match": deviations / n, "innings": []}
    phase_pass = 0
    for j in range(2):
        real_phase = phase_runs_real(real[j], overs[j])
        inn_report = {
            "team": real[j].team, "real_total": real[j].runs, "real_wickets": real[j].wickets,
            "sim_mean_total": round(statistics.mean(totals[j]), 1),
            "sim_total_90": interval(totals[j]),
            "total_percentile": round(percentile(totals[j], real[j].runs), 1),
            "sim_mean_wickets": round(statistics.mean(wickets[j]), 2),
            "phases": [],
        }
        for ph in range(3):
            lo, hi = interval(phases[j][ph])
            inside = lo <= real_phase[ph] <= hi
            phase_pass += inside
            inn_report["phases"].append({"phase": PHASES[ph], "real": real_phase[ph],
                                         "sim_mean": round(statistics.mean(phases[j][ph]), 1),
                                         "sim_90": (lo, hi), "inside": inside})
        report["innings"].append(inn_report)
    report["chasing_side_win_rate"] = round(chase_wins / n, 3)
    real_chase_won = rec.winner == real[1].team
    report["real_chasing_side_won"] = real_chase_won
    t1 = report["innings"][0]["total_percentile"]
    t2 = report["innings"][1]["total_percentile"]
    report["checks"] = {
        "first_innings_total_in_5_95": 5 <= t1 <= 95,
        "second_innings_total_in_5_95": 5 <= t2 <= 95 or real_chase_won,
        "phases_inside_90_at_least_5_of_6": phase_pass >= 5,
        "phases_inside": phase_pass,
    }
    return report


def league_shape(season, n_per_match=20, seed=0):
    """Replay every match of a season with real line-ups and compare average
    first-innings runs per phase and wickets with reality (spec check 3)."""
    from cricket_captain import cricsheet
    from cricket_captain.ballmodel import BallModel
    from cricket_captain.engine import Match
    ms = cricsheet.load_matches()
    games = [m for m in ms if m.season == season and len(m.innings) == 2 and m.overs == 20
             and not (m.innings[1].target_overs and m.innings[1].target_overs < 20)]
    model = BallModel(ms, max(m.date for m in games))      # one model for the season (diagnostic)
    real = {"runs": [], "wkts": [], "phase": [[], [], []]}
    sim = {"runs": [], "wkts": [], "phase": [[], [], []]}
    for g in games:
        rp = phase_runs_real(g.innings[0], 20)
        real["runs"].append(g.innings[0].runs)
        real["wkts"].append(g.innings[0].wickets)
        for ph in range(3):
            real["phase"][ph].append(rp[ph])
        t1 = presets.team_from_record(g, g.innings[0].team, model)
        t2 = presets.team_from_record(g, g.innings[1].team, model)
        for i in range(n_per_match):
            match = Match(model, t1, t2, seed=f"{seed}:{g.id}:{i}")   # distinct stream per match
            caps = presets.real_captains(g, match.teams)
            while not match.result and len(match.innings) == 1:
                d = match.decision()
                if d:
                    caps[d[1]].decide(match, d[0])
                else:
                    match.step()
            inn = match.innings[0]
            sim["runs"].append(inn.runs)
            sim["wkts"].append(inn.wickets)
            for ph, r in enumerate(phase_runs_sim(inn)):
                sim["phase"][ph].append(r)
    mean = statistics.mean
    out = {"season": season, "matches": len(games), "n_per_match": n_per_match,
           "real_first_innings": round(mean(real["runs"]), 1), "sim_first_innings": round(mean(sim["runs"]), 1),
           "real_wickets": round(mean(real["wkts"]), 2), "sim_wickets": round(mean(sim["wkts"]), 2)}
    for ph in range(3):
        out[f"real_{PHASES[ph]}"] = round(mean(real["phase"][ph]), 1)
        out[f"sim_{PHASES[ph]}"] = round(mean(sim["phase"][ph]), 1)
    out["within_5pct"] = abs(out["sim_first_innings"] / out["real_first_innings"] - 1) <= 0.05
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("match_ids", nargs="*", default=list(presets.SHOWCASE))
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--season", help="run the league-shape check for this season instead")
    args = ap.parse_args(argv)
    if args.season:
        print(json.dumps(league_shape(args.season, seed=args.seed), indent=1))
        return
    for mid in args.match_ids:
        r = replay(mid, args.n, args.seed)
        if args.json:
            print(json.dumps(r))
            continue
        print(f"\n{r['match']}  ({r['real']})  n={r['n']}")
        for inn in r["innings"]:
            lo, hi = inn["sim_total_90"]
            print(f"  {inn['team']}: real {inn['real_total']}/{inn['real_wickets']}, "
                  f"sim mean {inn['sim_mean_total']} (90%: {lo}-{hi}, mean wkts {inn['sim_mean_wickets']}), "
                  f"real total at percentile {inn['total_percentile']}")
            for ph in inn["phases"]:
                print(f"     {ph['phase']:9s} real {ph['real']:3d}  sim {ph['sim_mean']:5.1f} "
                      f"90% {ph['sim_90'][0]}-{ph['sim_90'][1]}  {'ok' if ph['inside'] else 'OUTSIDE'}")
        print(f"  chasing side wins {100 * r['chasing_side_win_rate']:.1f}% of replays "
              f"(real: {'won' if r['real_chasing_side_won'] else 'lost'}); "
              f"script deviations/match {r['script_deviations_per_match']:.2f}")
        print(f"  checks: {r['checks']}")


if __name__ == "__main__":
    main()
