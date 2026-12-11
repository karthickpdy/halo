"""Ball outcome model fitted to Cricsheet data.

One delivery has two stages:
  1. extras: wide or no-ball, driven by the bowler (shrunk to the league rate);
  2. a legal-ball outcome in LEGAL = 0, 1, 2, 3, 4, 6, W, bye.

    P(legal outcome k) ∝ league[innings][phase][k] × position[k] × settle[k]
                         × batter[k] × bowler[k] × (game knobs)

Each factor is an observed/expected ratio against everything before it, with
empirical-Bayes shrinkage: a player with few balls stays close to 1 (a batter
falls back to their batting-position average, so tailenders bat like tailenders).
League rates are per competition, season, innings and phase, so a player's
rating is relative to the cricket they played (IPL or T20I, and the era).

Game knobs (aggression, plans, matchups, conditions, form) are NOT in the data:
see mechanics.py. This module also keeps the older four-level intent knobs used
by the IPL prototype.
"""

import bisect
import datetime as dt
from collections import defaultdict

LEGAL = ("0", "1", "2", "3", "4", "6", "W", "bye")
RUNS = {"0": 0, "1": 1, "2": 2, "3": 3, "4": 4, "6": 6, "W": 0, "bye": 1}
K = len(LEGAL)
WICKET = LEGAL.index("W")

INTENTS = ("defend", "normal", "attack", "all_out")
FIELDS = ("attacking", "balanced", "defensive")

# Hand-set knobs (not fitted). Order follows LEGAL.
INTENT_KNOB = {
    "defend":  (1.25, 1.05, 0.95, 0.95, 0.60, 0.40, 0.60, 1.0),
    "normal":  (1.0,) * K,
    "attack":  (0.85, 0.90, 1.00, 1.00, 1.30, 1.60, 1.45, 1.0),
    "all_out": (0.80, 0.75, 0.90, 1.00, 1.50, 2.20, 2.10, 1.0),
}
FIELD_KNOB = {
    "attacking": (1.00, 0.92, 0.95, 1.00, 1.12, 1.00, 1.15, 1.0),
    "balanced":  (1.0,) * K,
    "defensive": (0.95, 1.10, 1.10, 1.00, 0.82, 0.95, 0.88, 1.0),
}

SETTLE_EDGES = (5, 10, 20)        # balls faced before this ball: 0-4, 5-9, 10-19, 20+
POS_BUCKETS = (3, 5, 7)           # batting position 1-3, 4-5, 6-7, 8-11
BAT_PRIOR = 200                   # pseudo-balls of shrinkage
BOWL_PRIOR = 300
BOWL_PHASE_PRIOR = 180            # phase-specific bowler residual shrinkage
BAT_STYLE_PRIOR = 150             # batter vs pace/spin residual shrinkage
GROUP_PRIOR = 2000                 # pseudo-balls shrinking a national side's level toward the pool
WINDOW_YEARS = 4
MIN_SEASON_MATCHES = 30           # fewer current-season matches: blend in the previous season
DISMISSALS = ("caught", "bowled", "run out", "lbw", "caught and bowled", "stumped", "hit wicket")


def phase_of(over, overs=20):
    pp = int(overs * 0.3 + 0.5)
    death = int(overs * 0.2 + 0.5)
    if over < pp:
        return 0
    if over >= overs - death:
        return 2
    return 1


def settle_bucket(balls_faced):
    return bisect.bisect_right(SETTLE_EDGES, balls_faced)


def pos_bucket(position):
    return bisect.bisect_left(POS_BUCKETS, position)


def legal_outcome(ball):
    if ball.player_out:
        return WICKET
    if ball.bye:
        return LEGAL.index("bye")
    r = ball.batter_runs
    r = 4 if r == 5 else (6 if r > 6 else r)
    return LEGAL.index(str(r))


class Obs:
    """One legal ball with the context the factors need."""
    __slots__ = ("phase", "batter", "bowler", "pos", "settle", "k", "env")

    def __init__(self, phase, batter, bowler, pos, settle, k, env):
        self.phase, self.batter, self.bowler = phase, batter, bowler
        self.pos, self.settle, self.k, self.env = pos, settle, k, env


def observations(matches):
    """Flatten matches into legal-ball observations and per-bowler extras counts."""
    obs = []
    extras = defaultdict(lambda: [0, 0, 0])   # bowler -> [deliveries, wides, noballs]
    phase_extras = [[0, 0, 0] for _ in range(3)]
    kinds = defaultdict(int)
    keepers = defaultdict(int)
    for m in matches:
        for inn_idx, inn in enumerate(m.innings[:2]):
            order = {}
            faced = defaultdict(int)
            for b in inn.balls:
                for name in (b.batter, b.non_striker):
                    order.setdefault(name, len(order) + 1)
                ph = phase_of(b.over, m.overs)
                e = extras[b.bowler]
                e[0] += 1
                phase_extras[ph][0] += 1
                if b.wide or b.noball:
                    idx = 1 if b.wide else 2
                    e[idx] += 1
                    phase_extras[ph][idx] += 1
                    continue
                obs.append(Obs(ph, b.batter, b.bowler, pos_bucket(order[b.batter]),
                               settle_bucket(faced[b.batter]), legal_outcome(b), (m.competition, m.season, inn_idx, ph)))
                faced[b.batter] += 1
                if b.wicket_kind in DISMISSALS:
                    kinds[b.wicket_kind] += 1
                    if b.wicket_kind == "stumped" and b.fielder:
                        keepers[b.fielder] += 1
    return obs, extras, phase_extras, kinds, keepers


def env_fallback(env, innings, phase):
    """Average of all environments for one innings and phase (used if the chosen one is empty)."""
    rows = [v for (comp, season, i, ph), v in env.items() if i == innings and ph == phase]
    return tuple(_normalize([sum(r[k] for r in rows) for k in range(K)]))


def _normalize(v):
    s = sum(v)
    return [x / s for x in v]


def _fit_factor(obs, key, base, prior, toward=None):
    """Shrunk observed/expected ratio per outcome for each value of key(obs). Shrinks toward
    1 (the pool), or toward toward(g) (e.g. the player's national side)."""
    observed = defaultdict(lambda: [0.0] * K)
    expected = defaultdict(lambda: [0.0] * K)
    count = defaultdict(int)
    for o in obs:
        g = key(o)
        observed[g][o.k] += 1
        e = expected[g]
        for k, p in enumerate(base(o)):
            e[k] += p
        count[g] += 1
    out = {}
    for g, obs_k in observed.items():
        n = count[g]
        exp_k = expected[g]
        t = toward(g) if toward else ONES
        out[g] = tuple((obs_k[k] + prior * t[k] * exp_k[k] / n) / (exp_k[k] + prior * exp_k[k] / n)
                       if exp_k[k] > 0 else t[k] for k in range(K))
    return out


def _mul(*vs):
    out = [1.0] * K
    for v in vs:
        for k in range(K):
            out[k] *= v[k]
    return out


ONES = (1.0,) * K


def _known_bowler_spin():
    """Bowler -> True (spin) / False (pace) for players with known styles in squads.py."""
    try:
        from cricket_captain import squads
    except ImportError:
        return {}
    out = {}
    for sq in squads.SQUADS_2024.values():
        for p in sq.players:
            if p.bowl:
                out[p.name] = p.spinner
    return out


class BallModel:
    """Player cards and outcome probabilities from matches before `before`."""

    def __init__(self, matches, before=None, years=WINDOW_YEARS, env_matches=None, bowler_spin=None):
        """env_matches: the matches whose scoring level the simulation plays at
        (e.g. the tournament so far). Default: the latest season of the latest
        competition in the window."""
        before = before or "9999-12-31"
        start = (dt.date.fromisoformat(before) - dt.timedelta(days=365 * years)).isoformat() \
            if before != "9999-12-31" else "0000-00-00"
        window = [m for m in matches if start <= m.date < before]
        if not window:
            raise ValueError(f"no matches between {start} and {before}")
        self.before, self.window_start, self.n_matches = before, start, len(window)
        obs, extras, phase_extras, kinds, keepers = observations(window)
        self.n_balls = len(obs)

        # League environment per season and phase: scoring levels drift between
        # seasons (e.g. the 2023 Impact Player rule), so every factor is fitted
        # against its own season, and the simulation uses the current season.
        env_counts = defaultdict(lambda: [0.0] * K)
        for o in obs:
            env_counts[o.env][o.k] += 1
        env = {key: tuple(_normalize(c)) for key, c in env_counts.items()}
        if env_matches:
            current = None
            env_obs = observations([m for m in env_matches if m.date < before])[0]
            self.environment = f"{len(env_matches)} matches given"
        else:
            comp = window[-1].competition
            same = [m for m in window if m.competition == comp]
            seasons = sorted({m.season for m in same}, key=lambda s: max(m.date for m in same if m.season == s))
            current = [seasons[-1]]
            if sum(m.season == seasons[-1] for m in same) < MIN_SEASON_MATCHES and len(seasons) > 1:
                current.append(seasons[-2])
            env_obs = [o for o in obs if o.env[0] == comp and o.env[1] in current]
            self.environment = f"{comp} {', '.join(current)}"
        self.environment_seasons = current
        counts = [[[0.0] * K for _ in range(3)] for _ in range(2)]
        for o in env_obs:
            counts[o.env[2]][o.phase][o.k] += 1
        self.league = [[tuple(_normalize(c)) if sum(c) else env_fallback(env, i, ph)
                        for ph, c in enumerate(by_phase)] for i, by_phase in enumerate(counts)]

        # Position and settling-in effects differ by phase (new batters swing at once at the death).
        self.pos = _fit_factor(obs, lambda o: (o.phase, o.pos), lambda o: env[o.env], 0)
        self.settle = _fit_factor(obs, lambda o: (o.phase, o.settle),
                                  lambda o: _normalize(_mul(env[o.env], self.pos[(o.phase, o.pos)])), 0)

        def base_bat(o):
            return _normalize(_mul(env[o.env], self.pos[(o.phase, o.pos)],
                                   self.settle[(o.phase, o.settle)]))

        # Players are shrunk toward their national side's level (fitted from all its players'
        # balls), not toward the whole pool: a USA player with a thin record should look like
        # the USA, not like an average IPL or full-member player. Players with no T20I record
        # (IPL only) are shrunk toward the pool.
        self.country = {}
        for m in window:
            if m.competition == "T20I":
                for team, names in m.players.items():
                    for n in names:
                        self.country[n] = team

        def side_level(base, who):
            known = [o for o in obs if who(o) in self.country]
            return _fit_factor(known, lambda o: self.country[who(o)], base, GROUP_PRIOR)

        def toward(levels):
            return lambda name: levels.get(self.country.get(name), ONES)

        bat_who, bowl_who = (lambda o: o.batter), (lambda o: o.bowler)
        side_bat = side_level(base_bat, bat_who)
        self.bat = _fit_factor(obs, bat_who, base_bat, BAT_PRIOR, toward(side_bat))

        def base_bowl(o):
            return _normalize(_mul(base_bat(o), self.bat[o.batter]))

        self.side_bowl = side_level(base_bowl, bowl_who)
        self.bowl = _fit_factor(obs, bowl_who, base_bowl, BOWL_PRIOR, toward(self.side_bowl))

        # second pass: batters given the bowlers they faced
        def base_bat2(o):
            return _normalize(_mul(base_bat(o), self.bowl[o.bowler]))

        self.side_bat = side_level(base_bat2, bat_who)
        self.bat = _fit_factor(obs, bat_who, base_bat2, BAT_PRIOR, toward(self.side_bat))

        # Phase-specific bowler residuals (powerplay / middle / death) shrunk toward 1.
        def base_bowl_phase(o):
            return _normalize(_mul(base_bowl(o), self.bowl[o.bowler]))

        self.bowl_phase = _fit_factor(obs, lambda o: (o.bowler, o.phase), base_bowl_phase, BOWL_PHASE_PRIOR)

        # Batter vs pace / spin residuals shrunk toward 1 (uses known bowler styles).
        spin_map = _known_bowler_spin() if bowler_spin is None else bowler_spin
        styled_obs = [o for o in obs if o.bowler in spin_map]

        def base_bat_style(o):
            return _normalize(_mul(base_bat2(o), self.bat[o.batter], self.bowl_phase[(o.bowler, o.phase)]))

        self.bat_style = _fit_factor(styled_obs, lambda o: (o.batter, spin_map[o.bowler]),
                                     base_bat_style, BAT_STYLE_PRIOR) if styled_obs else {}

        self.extras_rate = []
        for d, w, n in phase_extras:
            self.extras_rate.append((w / d, n / d))
        self.bowler_extras = {}
        for name, (d, w, n) in extras.items():
            lw = sum(p[1] for p in phase_extras) / sum(p[0] for p in phase_extras)
            ln = sum(p[2] for p in phase_extras) / sum(p[0] for p in phase_extras)
            self.bowler_extras[name] = ((w + BOWL_PRIOR * lw) / (d + BOWL_PRIOR) / lw,
                                        (n + BOWL_PRIOR * ln) / (d + BOWL_PRIOR) / ln)
        total = sum(kinds.values())
        self.wicket_kinds = sorted(((k, v / total) for k, v in kinds.items()), key=lambda x: -x[1])
        self.keepers = dict(keepers)
        self.balls_batted = defaultdict(int)
        self.balls_bowled = defaultdict(int)
        pos_count = defaultdict(lambda: [0] * (len(POS_BUCKETS) + 1))
        for o in obs:
            self.balls_batted[o.batter] += 1
            self.balls_bowled[o.bowler] += 1
            pos_count[o.batter][o.pos] += 1
        self.usual_pos = {n: max(range(len(c)), key=c.__getitem__) for n, c in pos_count.items()}
        self._cache = {}
        self._base = {}

    # ---------- probabilities ----------

    def base_probs(self, batter, bowler, innings, phase, position, balls_faced, bowl_is_spin=None):
        """Fitted legal-ball probabilities with no game knobs (cached).
        Known batters use their intrinsic usual position bucket rather than the live slot,
        so promoting a tailender never upgrades them to top-order batting stats."""
        pb = self.usual_pos[batter] if batter in self.usual_pos else pos_bucket(position)
        sb = settle_bucket(balls_faced)
        spin_key = None if bowl_is_spin is None else bool(bowl_is_spin)
        key = (batter, bowler, innings, phase, pb, sb, spin_key)
        p = self._base.get(key)
        if p is None:
            factors = [
                self.league[innings][phase],
                self.pos.get((phase, pb), ONES),
                self.settle.get((phase, sb), ONES),
                self.bat.get(batter, ONES),
                self.bowl.get(bowler, ONES),
                self.bowl_phase.get((bowler, phase), ONES),
            ]
            if spin_key is not None:
                factors.append(self.bat_style.get((batter, spin_key), ONES))
            p = tuple(_normalize(_mul(*factors)))
            self._base[key] = p
        return p

    def run_out_share(self):
        return dict(self.wicket_kinds).get("run out", 0.07)

    def legal_probs(self, batter, bowler, innings, phase, position, balls_faced,
                    intent="normal", field="balanced", free_hit=False):
        """innings: 0 batting first, 1 chasing. phase: 0 powerplay, 1 middle, 2 death."""
        key = (batter, bowler, innings, phase, pos_bucket(position), settle_bucket(balls_faced),
               intent, field, free_hit)
        p = self._cache.get(key)
        if p is None:
            v = _mul(self.league[innings][phase], self.pos.get((phase, key[4]), ONES),
                     self.settle.get((phase, key[5]), ONES),
                     self.bat.get(batter, ONES), self.bowl.get(bowler, ONES),
                     INTENT_KNOB[intent], FIELD_KNOB[field])
            if free_hit:
                v[WICKET] *= dict(self.wicket_kinds).get("run out", 0.1)
            p = tuple(_normalize(v))
            self._cache[key] = p
        return p

    def extras_probs(self, bowler, phase):
        w, n = self.extras_rate[phase]
        fw, fn = self.bowler_extras.get(bowler, (1.0, 1.0))
        return w * fw, n * fn

    def expected(self, batter, bowler, innings, phase, position, balls_faced,
                 intent="normal", field="balanced"):
        """(runs per legal ball, wicket probability per legal ball)."""
        p = self.legal_probs(batter, bowler, innings, phase, position, balls_faced, intent, field)
        return sum(p[k] * RUNS[LEGAL[k]] for k in range(K)), p[WICKET]

    def sample_legal(self, rng, *args, **kw):
        p = self.legal_probs(*args, **kw)
        x = rng.random()
        for k in range(K):
            x -= p[k]
            if x < 0:
                return LEGAL[k]
        return LEGAL[0]

    def sample_wicket_kind(self, rng):
        x = rng.random()
        for kind, p in self.wicket_kinds:
            x -= p
            if x < 0:
                return kind
        return "caught"

    def card(self, name, assume_average=False):
        """Readable summary of a player for UIs and prompts. With assume_average, a player with
        no data gets the average player's figures (which is what the simulation uses for them)."""
        bat = self.bat.get(name, ONES if assume_average else None)
        bowl = self.bowl.get(name, ONES if assume_average else None)
        out = {"name": name, "balls_batted": self.balls_batted.get(name, 0),
               "balls_bowled": self.balls_bowled.get(name, 0)}
        mid = self.league[0][1]
        if bat:
            p = _normalize(_mul(mid, self.pos[(1, self.usual_pos.get(name, 0))], bat))
            out["bat_sr"] = round(100 * sum(p[k] * RUNS[LEGAL[k]] for k in range(K)), 1)
            out["bat_balls_per_out"] = round(1 / p[WICKET], 1)
        if bowl:
            p = _normalize(_mul(mid, bowl))
            out["bowl_econ"] = round(6 * sum(p[k] * RUNS[LEGAL[k]] for k in range(K)), 2)
            out["bowl_balls_per_wkt"] = round(1 / p[WICKET], 1)
        return out


_models = {}


def model_for(matches, before):
    if before not in _models:
        _models[before] = BallModel(matches, before)
    return _models[before]


if __name__ == "__main__":
    from cricket_captain.cricsheet import load_matches
    ms = load_matches()
    bm = BallModel(ms, "2021-10-15")
    print(f"window: {bm.n_matches} matches, {bm.n_balls} legal balls before {bm.before}")
    for ph, name in enumerate(("powerplay", "middle", "death")):
        p = bm.league[0][ph]
        rpb = sum(p[k] * RUNS[LEGAL[k]] for k in range(K))
        print(f"  {name:9s} {6 * rpb:.2f} rpo, wicket every {1 / p[WICKET]:.0f} legal balls")
    print("position factors (phase, bucket): (4s, 6s, W)",
          {b: (round(f[4], 2), round(f[5], 2), round(f[6], 2)) for b, f in sorted(bm.pos.items())})
    print("settle factors (phase, bucket): (4s, 6s, W)",
          {b: (round(f[4], 2), round(f[5], 2), round(f[6], 2)) for b, f in sorted(bm.settle.items())})
    print("wicket kinds:", [(k, round(v, 3)) for k, v in bm.wicket_kinds])
    for n in ("MS Dhoni", "RD Gaikwad", "SN Thakur", "SP Narine", "CV Varun", "JR Hazlewood",
              "Shubman Gill", "VR Iyer", "LH Ferguson"):
        print("  ", bm.card(n))
