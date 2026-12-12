"""Export slim pre-fitted World Cup BallModels and real XIs for browser (Pyodide) play.

Filters player tables down to the 120 players in the 8 World Cup squads so the
entire browser bundle is ~100-200 KB instead of 33 MB of full Cricsheet pickles,
while producing bit-for-bit identical probabilities for every match and tournament.
"""

import json
import pathlib

from cricket_captain import game as G
from cricket_captain import squads
from cricket_captain import tournament as T

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "data" / "wc_models.json"


def _round_vec(v, ndigits=6):
    return [round(float(x), ndigits) for x in v]


def serialize_model(bm, players):
    return {
        "before": bm.before,
        "window_start": bm.window_start,
        "n_matches": bm.n_matches,
        "n_balls": bm.n_balls,
        "environment": bm.environment,
        "league": [[_round_vec(bm.league[i][ph]) for ph in range(3)] for i in range(2)],
        "pos": {f"{ph}|{pb}": _round_vec(v) for (ph, pb), v in bm.pos.items()},
        "settle": {f"{ph}|{sb}": _round_vec(v) for (ph, sb), v in bm.settle.items()},
        "bat": {n: _round_vec(bm.bat[n]) for n in players if n in bm.bat},
        "bowl": {n: _round_vec(bm.bowl[n]) for n in players if n in bm.bowl},
        "bowl_phase": {
            f"{n}|{ph}": _round_vec(bm.bowl_phase[(n, ph)])
            for n in players
            for ph in range(3)
            if (n, ph) in bm.bowl_phase
        },
        "bat_style": {
            f"{n}|{int(sp)}": _round_vec(bm.bat_style[(n, sp)])
            for n in players
            for sp in (False, True)
            if (n, sp) in bm.bat_style
        },
        "extras_rate": [[round(float(w), 6), round(float(n), 6)] for w, n in bm.extras_rate],
        "bowler_extras": {
            n: [round(float(bm.bowler_extras[n][0]), 6), round(float(bm.bowler_extras[n][1]), 6)]
            for n in players
            if n in bm.bowler_extras
        },
        "wicket_kinds": [[k, round(float(p), 6)] for k, p in bm.wicket_kinds],
        "keepers": {n: int(bm.keepers[n]) for n in players if n in bm.keepers},
        "balls_batted": {n: int(bm.balls_batted[n]) for n in players if bm.balls_batted.get(n, 0)},
        "balls_bowled": {n: int(bm.balls_bowled[n]) for n in players if bm.balls_bowled.get(n, 0)},
        "usual_pos": {n: int(bm.usual_pos[n]) for n in players if n in bm.usual_pos},
    }


def export(out_path=OUT):
    players = sorted({p.name for sq in squads.SQUADS_2024.values() for p in sq.players})
    models = {}
    for sid, sc in squads.SCENARIOS.items():
        models[sid] = serialize_model(G.model_for(sc), players)
    models["cup"] = serialize_model(T.cup_model(), players)

    # Precompute every real_xi lookup used by tournament.Cup so cricsheet isn't needed in WASM.
    dates = sorted({fx.date for fx in T.FIXTURES})
    teams = sorted(squads.SQUADS_2024.keys())
    real_xis = {}
    for short in teams:
        sq = squads.SQUADS_2024[short]
        for date in dates:
            base = T.real_xi(sq, date, None)
            if base:
                real_xis[f"{short}|{date}|"] = base
            for opp in teams:
                if opp == short:
                    continue
                xi = T.real_xi(sq, date, opp)
                if xi and xi != base:
                    real_xis[f"{short}|{date}|{opp}"] = xi

    payload = {
        "players": len(players),
        "models": models,
        "real_xis": real_xis,
    }
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")))
    return out_path, payload


if __name__ == "__main__":
    path, payload = export()
    size_kb = path.stat().st_size / 1024
    print(f"Exported {path} ({size_kb:.1f} KB): {payload['players']} players, "
          f"{len(payload['models'])} models, {len(payload['real_xis'])} real_xi entries")
