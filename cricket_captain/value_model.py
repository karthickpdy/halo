"""Fast, dependency-free Win-Probability value model V(s) for Stage-1 candidate nomination.

Fits two L2-regularized logistic regressions (innings 1 and innings 2) via Newton-IRLS
on simulated matches across all 8 World Cup squads. Used strictly as a low-variance
Stage-1 candidate ranker in Expert Iteration (exit_data.py); every accepted label is
subsequently confirmed on fresh full-match synced rollouts.

    python3 -m cricket_captain.value_model --out cricket_captain/results/exit/value_model.json
"""

import argparse
import json
import math
import pathlib
import random
import time

from cricket_captain import mechanics as mx
from cricket_captain import squads
from cricket_captain import tournament as T
from cricket_captain.ballmodel import LEGAL, RUNS, WICKET
from cricket_captain.engine import DefaultCaptain, Match, par_rate

PITCH_PAR = {"flat": 175.0, "slow": 146.0, "turning": 146.0, "green": 150.0}


def player_strengths(model):
    """Scalar batting and phase-specific bowling strength for every player in SQUADS_2024."""
    bat_str = {}
    bowl_str = {}
    for sq in squads.SQUADS_2024.values():
        for p in sq.players:
            pr = model.base_probs(p.name, "", 0, 1, 10 if p.role == "tail" else 3, 10)
            sr = 100 * sum(pr[k] * RUNS[LEGAL[k]] for k in range(len(LEGAL)))
            bpo = 1 / pr[WICKET]
            bat_str[p.name] = (sr - 120.0) / 30.0 + (bpo - 18.0) / 10.0
            if p.bowl:
                vals = []
                for ph in (0, 1, 2):
                    pb = model.base_probs("", p.name, 0, ph, 3, 10, bowl_is_spin=p.spinner)
                    econ = 6 * sum(pb[k] * RUNS[LEGAL[k]] for k in range(len(LEGAL)))
                    wk = 6 * pb[WICKET]
                    vals.append((8.5 - econ) / 2.0 + (wk - 0.30) * 3.0)
                bowl_str[(p.name, 0)] = vals[0]
                bowl_str[(p.name, 1)] = vals[1]
                bowl_str[(p.name, 2)] = vals[2]
                bowl_str[p.name] = sum(vals) / 3.0
    return bat_str, bowl_str


def _rem_bat_strength(inn, bat_str):
    crease = [b for b in (inn.striker, inn.non_striker) if b]
    rem = crease + list(inn.yet_to_bat)
    if not rem:
        return -2.0
    weights = (1.0, 1.0, 0.8, 0.6, 0.45, 0.3, 0.2, 0.15, 0.1, 0.05, 0.05)
    tot = sum(w * bat_str.get(b, 0.0) for w, b in zip(weights, rem))
    wsum = sum(weights[:len(rem)])
    return tot / max(wsum, 1e-6)


def _rem_bowl_strength(inn, bowl_str):
    overs_left = max(1, inn.overs - inn.over_number)
    ph = inn.phase
    cands = []
    for b in inn.bowling.bowlers:
        rem = inn.quota - inn.overs_bowled(b)
        if rem > 0:
            s = 0.5 * bowl_str.get((b, ph), 0.0) + 0.5 * bowl_str.get((b, 2), 0.0)
            cands.append((s, rem))
    cands.sort(reverse=True)
    take = overs_left
    tot = 0.0
    used = 0
    for s, rem in cands:
        u = min(rem, take)
        tot += u * s
        used += u
        take -= u
        if take <= 0:
            break
    return tot / max(used, 1)


def _team_bat_strength(team, bat_str):
    vals = sorted((bat_str.get(p, 0.0) for p in team.players), reverse=True)[:7]
    return sum(vals) / max(len(vals), 1)


def _team_bowl_strength(team, bowl_str):
    vals = sorted((bowl_str.get(p, 0.0) for p in team.bowlers), reverse=True)[:5]
    return sum(vals) / max(len(vals), 1)


def features(match, bat_str, bowl_str):
    """Feature vector predicting P(current batting team wins).

    Uses effective wickets remaining `min(wl, max(1, overs_left))` so surplus wickets
    in the final over do not cause linear V(s) to over-value blocking.
    """
    inn = match.inn
    bl = inn.balls_left
    bl_f = bl / 120.0
    wl = 10 - inn.wickets
    wl_eff = min(float(wl), max(1.0, bl / 6.0 + 1.0)) / 10.0
    par_tot = PITCH_PAR.get(match.pitch, 155.0)
    crease = [b for b in (inn.striker, inn.non_striker) if b]
    set_bat = sum(min(inn.cards[b].balls, 25) / 25.0 for b in crease
                  if b in inn.cards and inn.batting.roles.get(b) != "tail")
    new_bat = sum(1.0 for b in crease if b in inn.cards and inn.cards[b].balls < 6)
    tail_bat = sum(1.0 for b in crease if inn.batting.roles.get(b) == "tail")
    r_bat = _rem_bat_strength(inn, bat_str)
    r_bowl = _rem_bowl_strength(inn, bowl_str)
    dew_h = 1.0 if match.dew == "heavy" else 0.0
    in_tail = 1.0 if (wl <= 3 and bl > 12) else 0.0

    if inn.number == 1:
        frac = inn.legal / 120.0
        exp_so_far = par_tot * (0.85 * frac + 0.15 * frac * frac)
        opp_bat = _team_bat_strength(inn.bowling, bat_str)
        our_bowl = _team_bowl_strength(inn.batting, bowl_str)
        return [
            1.0,
            bl_f,
            wl_eff,
            bl_f * wl_eff,
            inn.runs / 180.0,
            (inn.runs - exp_so_far) / 30.0,
            in_tail,
            set_bat * bl_f,
            new_bat * bl_f,
            tail_bat,
            r_bat,
            r_bowl,
            opp_bat,
            our_bowl,
            (par_tot - 155.0) / 20.0,
            dew_h,
        ]
    need = max(0, inn.need)
    par = par_rate(match) if bl > 0 else 8.0
    rrr = min(36.0, 6.0 * need / max(bl, 1))
    diff_rate = (rrr - par) / 6.0
    log_nb = math.log(max(need, 0.5) / max(bl, 1))
    need_per_wkt = min(3.0, need / max(wl, 0.5) / 40.0)
    return [
        1.0,
        bl_f,
        wl_eff,
        bl_f * wl_eff,
        need / 180.0,
        diff_rate,
        diff_rate * (1.0 - bl_f),
        log_nb,
        need_per_wkt,
        in_tail,
        set_bat * bl_f,
        new_bat * bl_f,
        tail_bat,
        r_bat,
        r_bowl,
        (par_tot - 155.0) / 20.0,
        dew_h,
    ]


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-min(z, 40.0)))
    e = math.exp(max(z, -40.0))
    return e / (1.0 + e)


def _solve_linear(A, b):
    n = len(b)
    M = [row[:] + [rhs] for row, rhs in zip(A, b)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        diag = M[col][col]
        if abs(diag) < 1e-12:
            continue
        for j in range(col, n + 1):
            M[col][j] /= diag
        for r in range(n):
            if r != col and M[r][col]:
                f = M[r][col]
                for j in range(col, n + 1):
                    M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def fit_logistic(X, y, l2=5.0, steps=12):
    d = len(X[0])
    w = [0.0] * d
    for _ in range(steps):
        g = [0.0] * d
        H = [[0.0] * d for _ in range(d)]
        for xi, yi in zip(X, y):
            p = sigmoid(sum(wj * xj for wj, xj in zip(w, xi)))
            err = p - yi
            wt = max(p * (1.0 - p), 1e-6)
            for j in range(d):
                xj = xi[j]
                g[j] += err * xj
                wx = wt * xj
                Hj = H[j]
                for k in range(j, d):
                    Hj[k] += wx * xi[k]
        for j in range(d):
            for k in range(j):
                H[j][k] = H[k][j]
            if j > 0:
                g[j] += l2 * w[j]
                H[j][j] += l2
            else:
                H[j][j] += 1e-6
        step = _solve_linear(H, g)
        w = [wj - sj for wj, sj in zip(w, step)]
        if max(abs(s) for s in step) < 1e-5:
            break
    return w


class ValueModel:
    def __init__(self, model, w1, w2, bat_str=None, bowl_str=None, meta=None):
        self.model = model
        self.w1, self.w2 = list(w1), list(w2)
        if bat_str is None or bowl_str is None:
            bat_str, bowl_str = player_strengths(model)
        self.bat_str, self.bowl_str = bat_str, bowl_str
        self.meta = meta or {}

    def predict(self, match, team):
        if match.result:
            if match.winner == "tie":
                return 0.5
            return 1.0 if match.winner == team else 0.0
        inn = match.inn
        x = features(match, self.bat_str, self.bowl_str)
        w = self.w1 if inn.number == 1 else self.w2
        p_bat = sigmoid(sum(wj * xj for wj, xj in zip(w, x)))
        return p_bat if inn.batting.short == team else 1.0 - p_bat

    def save(self, path):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump({"w1": self.w1, "w2": self.w2, "meta": self.meta}, f, indent=2)

    @classmethod
    def load(cls, path, model=None):
        model = model or T.cup_model()
        with open(path) as f:
            blob = json.load(f)
        return cls(model, blob["w1"], blob["w2"], meta=blob.get("meta"))


def collect_states(model, bat_str, bowl_str, seed0=4000, n_matches=2400):
    X1, y1, X2, y2 = [], [], [], []
    rng = random.Random(seed0)

    class Explorer(DefaultCaptain):
        def bowling(self, m):
            b, pl, fi = super().bowling(m)
            if rng.random() < 0.25:
                b = rng.choice(m.inn.legal_bowlers())
            if rng.random() < 0.35:
                pl = rng.choice(mx.PLANS)
                fi = rng.choice(mx.FIELDS)
            return b, pl, fi

        def batting(self, m):
            agg = super().batting(m)
            if rng.random() < 0.30:
                return {b: rng.choice(mx.AGGRESSION) for b in agg}
            return agg

    all_teams = list(squads.SQUADS_2024.values())
    venues = list(squads.VENUES.values())
    for k in range(n_matches):
        t1, t2 = rng.sample(all_teams, 2)
        v = rng.choice(venues)
        tm1 = T.make_team(t1, T.ai_pick_xi(t1, model, v.pitch))
        tm2 = T.make_team(t2, T.ai_pick_xi(t2, model, v.pitch))
        m = Match(model, tm1, tm2, seed=f"vtrain:{seed0}:{k}", venue=v.venue, pitch=v.pitch,
                  dew=rng.choice(["none", "none", "heavy"]), baseline_pitch=T.BASELINE_PITCH)
        caps = {tm1.short: Explorer() if k % 2 else DefaultCaptain(),
                tm2.short: Explorer() if k % 3 == 0 else DefaultCaptain()}
        snaps = []
        while not m.result:
            d = m.decision()
            if d and d[0] == "bowling":
                snaps.append((m.inn.number, m.inn.batting.short, features(m, bat_str, bowl_str)))
            m.play(caps, stop_at_over_end=True)
        for inn_no, bat_team, feat in snaps:
            outcome = 0.5 if m.winner == "tie" else (1.0 if m.winner == bat_team else 0.0)
            if inn_no == 1:
                X1.append(feat)
                y1.append(outcome)
            else:
                X2.append(feat)
                y2.append(outcome)
    return X1, y1, X2, y2


def fit_value_model(model=None, n_matches=2400, seed0=4000, l2=5.0):
    model = model or T.cup_model()
    t0 = time.time()
    bat_str, bowl_str = player_strengths(model)
    X1, y1, X2, y2 = collect_states(model, bat_str, bowl_str, seed0=seed0, n_matches=n_matches)
    w1 = fit_logistic(X1, y1, l2=l2)
    w2 = fit_logistic(X2, y2, l2=l2)
    # Held-out validation Brier score
    X1v, y1v, X2v, y2v = collect_states(model, bat_str, bowl_str, seed0=seed0 + 900, n_matches=min(400, max(60, n_matches // 6)))
    b1 = sum((sigmoid(sum(a * b for a, b in zip(w1, x))) - y) ** 2 for x, y in zip(X1v, y1v)) / max(1, len(y1v))
    b2 = sum((sigmoid(sum(a * b for a, b in zip(w2, x))) - y) ** 2 for x, y in zip(X2v, y2v)) / max(1, len(y2v))
    meta = {
        "seed0": seed0, "n_matches": n_matches, "l2": l2,
        "n_states_inn1": len(y1), "n_states_inn2": len(y2),
        "brier_inn1": round(b1, 4), "brier_inn2": round(b2, 4),
        "seconds": round(time.time() - t0, 1),
    }
    return ValueModel(model, w1, w2, bat_str, bowl_str, meta=meta)


def main():
    ap = argparse.ArgumentParser(description="Fit and save the fast CPU Win-Probability ValueModel V(s)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--matches", type=int, default=2400)
    ap.add_argument("--seed0", type=int, default=4000)
    args = ap.parse_args()
    vm = fit_value_model(n_matches=args.matches, seed0=args.seed0)
    vm.save(args.out)
    print(json.dumps(vm.meta, indent=2))


if __name__ == "__main__":
    main()
