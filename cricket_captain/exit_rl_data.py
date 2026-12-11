"""Multi-team Confirmed-Tier Offline GRPO data generator for the upgraded cricket simulator.

1. build_moments: samples live in-match decision points across the 6 training teams
   (IND, ENG, WI, BAN, AFG, USA — SA and AUS held out) on seeds 3200+, excluding all
   eval/dev prompts.
2. score_confirmed_groups: given K sampled replies per moment (from ExIt Round 2 at T=0.85),
   runs two-stage paired scoring:
     - Stage 1 (N1 synced full-match rollouts): estimates win-prob gain per distinct legal action.
     - Stage 2 (N2 fresh synced rollouts, independent seed namespace): applies
       rl_preferences.confirmed_tiers() so ONLY statistically confirmed tactical distinctions
       (margin >= 1.0 pt, one-sided Bonferroni 95% lower bound) get distinct integer ranks.
   Invalid replies always rank at -1 (below every legal tier >= 0). Groups with zero
   confirmed signal (all tied) are counted and excluded from the training JSONL so GRPO
   never trains on Monte Carlo noise.
"""

from collections import Counter, defaultdict
import json
import multiprocessing as mp
import pathlib
import random
import time

from cricket_captain import decision_quality as DQ
from cricket_captain import evaluate as E
from cricket_captain import llm_captain as L
from cricket_captain import records
from cricket_captain import rl_data as R
from cricket_captain import rl_preferences as RP
from cricket_captain.engine import DefaultCaptain

DEFAULT_TEAMS = ("IND", "ENG", "WI", "BAN", "AFG", "USA")


class MultiTeamMomentFinder(E.MomentFinder):
    def __init__(self, cup_seed, team, rate, moments, exclude):
        super().__init__(cup_seed, rate, moments, exclude)
        self.team = team

    def __call__(self, messages, ctx):
        before = len(self.moments)
        reply = super().__call__(messages, ctx)
        if len(self.moments) > before:
            self.moments[-1]["team"] = self.team
        return reply


def build_moments(cups=60, seed0=3200, rate=0.14, teams=DEFAULT_TEAMS, exclude_files=()):
    exclude = set()
    for p in exclude_files:
        p = pathlib.Path(p)
        if p.exists():
            with open(p) as f:
                for line in f:
                    obj = json.loads(line)
                    msgs = obj.get("messages") or obj.get("prompt") or []
                    u = next((m["content"] for m in msgs if m["role"] == "user"), None)
                    if u:
                        exclude.add(u)
    moments = []
    for i in range(cups):
        s = seed0 + i
        team = teams[i % len(teams)]
        L.run_cups(MultiTeamMomentFinder(s, team, rate, moments, exclude), cups=1, seed=s, human=team)
    return moments


def _outcomes_team(snap, team, key, n, tag):
    wins = []
    caps = {t: DefaultCaptain() for t in snap.teams}
    for i in range(n):
        c = snap.clone(seed=f"rlc:{tag}:{i}", synced=True)
        DQ.apply(c, key)
        c.play(caps)
        wins.append(1.0 if c.winner == team else (0.5 if c.winner == "tie" else 0.0))
    return wins


class ConfirmedGroupScorer(E.Scorer):
    """Replays a multi-team cup and scores sampled groups with Stage-1 + Stage-2 confirmed tiers."""

    def __init__(self, cup_seed, team, wanted, replies, rows, n1=200, n2=300, margin=1.0):
        super().__init__(cup_seed, wanted, None, rows, 0)
        self.team = team
        self.replies = replies
        self.n1, self.n2, self.margin = n1, n2, margin

    def score(self, moment, messages, ctx):
        match, kind = ctx["match"], ctx["kind"]
        snap = match.clone()
        rep_list = self.replies[(self.cup_seed, self.team, self.count)]
        parsed = []
        distinct_legal = {}
        for reply in rep_list:
            trace = []
            cap = L.ModelCaptain(self.team, R.Canned(reply), trace)
            cap.decide(snap.clone(), kind)
            rec = trace[-1]
            if not rec.get("valid"):
                parsed.append((reply, None))
            else:
                act = list(DQ.key_of(kind, rec["action"]))
                key = json.dumps(act)
                distinct_legal[key] = act
                parsed.append((reply, key))

        # No distinct legal alternatives: either all identical legal (no signal) or valid vs invalid only
        if len(distinct_legal) <= 1:
            tiers = {k: 0 for k in distinct_legal}
            raw_pts = {k: 0.0 for k in distinct_legal}
            stage2_ran = False
        else:
            # Stage 1: paired synced rollouts to establish nominal ordering
            tag1 = f"s1:{self.team}:{self.cup_seed}:{self.count}"
            rules_act = DQ.rules_action(snap, kind)
            base1 = _outcomes_team(snap, self.team, rules_act, self.n1, tag1)
            raw_pts = {}
            for key, act in distinct_legal.items():
                if tuple(act) == rules_act:
                    raw_pts[key] = 0.0
                else:
                    o = _outcomes_team(snap, self.team, tuple(act), self.n1, tag1)
                    g, _ = DQ.paired(o, base1)
                    raw_pts[key] = round(100.0 * g, 3)

            # Stage 2: fresh independent confirmation draws only if Stage-1 spread clears margin
            if max(raw_pts.values()) - min(raw_pts.values()) >= self.margin:
                tag2 = f"s2:{self.team}:{self.cup_seed}:{self.count}"
                outcomes2 = {key: _outcomes_team(snap, self.team, tuple(act), self.n2, tag2)
                             for key, act in distinct_legal.items()}
                tiers = RP.confirmed_tiers(raw_pts, outcomes2, self.margin)
                stage2_ran = True
            else:
                tiers = {k: 0 for k in distinct_legal}
                stage2_ran = False

        rewards = [tiers[key] if key is not None else -1 for _, key in parsed]
        raw_rewards = [raw_pts[key] if key is not None else R.INVALID_REWARD for _, key in parsed]
        return {
            "prompt": moment["messages"],
            "completions": [[{"role": "assistant", "content": rep}] for rep, _ in parsed],
            "rewards": rewards,
            "meta": {
                "cup_seed": self.cup_seed,
                "team": self.team,
                "call": self.count,
                "kind": kind,
                "actions": [distinct_legal[k] if k is not None else None for _, k in parsed],
                "raw_rewards": raw_rewards,
                "legal_tiers": len(set(tiers.values())) if tiers else 0,
                "n_distinct_legal": len(distinct_legal),
                "stage2_ran": stage2_ran,
                "n1": self.n1,
                "n2": self.n2 if stage2_ran else 0,
                "margin": self.margin,
            },
        }


_SCORE_CFG = {}


def _score_one_cup(job):
    cup_seed, team, wanted, replies = job
    rows = []
    L.run_cups(
        ConfirmedGroupScorer(cup_seed, team, wanted, replies, rows,
                             n1=_SCORE_CFG["n1"], n2=_SCORE_CFG["n2"], margin=_SCORE_CFG["margin"]),
        cups=1, seed=cup_seed, human=team,
    )
    return rows


def score_confirmed_groups(moments, replies, workers=30, n1=200, n2=300, margin=1.0):
    by_cup = defaultdict(dict)
    for m in moments:
        by_cup[(m["cup_seed"], m["team"])][m["call"]] = m
    jobs = [(c, t, w, replies) for (c, t), w in sorted(by_cup.items())]
    _SCORE_CFG.update(n1=n1, n2=n2, margin=margin)
    if workers > 1:
        from cricket_captain.tournament import cup_model
        cup_model()
        with mp.get_context("fork").Pool(workers) as pool:
            parts = pool.map(_score_one_cup, jobs, chunksize=1)
    else:
        parts = [_score_one_cup(j) for j in jobs]
    return [r for part in parts for r in part]
