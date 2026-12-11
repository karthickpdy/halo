"""Team selection, bowling plans, standing orders, mechanics and calibration."""

import statistics
import unittest

from cricket_captain import game, mechanics as mx, squads
from cricket_captain.engine import DefaultCaptain, Match, OrdersCaptain, Orders


class Selection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lobby = game.Lobby("wc24-final", seed=1)
        cls.sc = cls.lobby.scenario

    def test_ai_xis_are_legal_for_every_pitch(self):
        for pitch in squads.PITCHES:
            for squad in (self.sc.human, self.sc.opponent):
                xi = game.ai_pick_xi(squad, self.lobby.model, pitch)
                self.assertEqual(squads.validate_xi(squad, xi), [], (pitch, squad.country, xi))

    def test_turning_pitch_picks_more_spin(self):
        def spinners(pitch):
            xi = game.ai_pick_xi(self.sc.human, self.lobby.model, pitch)
            return sum(self.sc.human.get(n).spinner for n in xi)
        self.assertGreaterEqual(spinners("turning"), spinners("green"))

    def test_auto_plan_is_legal(self):
        for pitch in squads.PITCHES:
            xi = game.ai_pick_xi(self.sc.human, self.lobby.model, pitch)
            plan = game.auto_bowling_plan(self.sc.human, xi, self.lobby.model, pitch)
            self.assertEqual(sorted(plan), list(range(20)))
            self.assertEqual(game.plan_conflicts(plan, {}, 4, None, 0, 20), set())

    def test_replan_repairs_conflicts(self):
        xi = self.sc.real_xi["India"]
        used = {"JJ Bumrah": 2, "AR Patel": 2}
        broken = {o: "JJ Bumrah" for o in range(6, 20)}
        plan = game.auto_bowling_plan(self.sc.human, xi, self.lobby.model, "slow", 20, 6, used, "AR Patel", keep=broken)
        self.assertEqual(game.plan_conflicts(plan, used, 4, "AR Patel", 6, 20), set())
        self.assertEqual(sorted(plan), list(range(6, 20)))

    def test_short_names_are_unique(self):
        for squad in (squads.INDIA_2024, squads.SOUTH_AFRICA_2024):
            shorts = [p.short for p in squad.players]
            self.assertEqual(len(shorts), len(set(shorts)))


class Mechanics(unittest.TestCase):
    def test_form_is_mean_neutral(self):
        import math
        import random
        rng = random.Random(0)
        n = 20000
        acc = [0.0] * 8
        for _ in range(n):
            k = mx.form_knob(math.exp(rng.gauss(0, mx.FORM_SD)), math.exp(rng.gauss(0, mx.FORM_SD)))
            for i in range(8):
                acc[i] += k[i] / n
        for v in acc:
            self.assertAlmostEqual(v, 1.0, delta=0.03)

    def test_defaults_are_neutral(self):
        knobs = mx.modifiers(aggression="balanced", plan="mix", field="balanced", bowl_style=None, bat_hand="R",
                             pitch="slow", phase=1, innings=0, dew="none", bat_form=None, bowl_form=None)
        base = (0.3, 0.4, 0.05, 0.01, 0.1, 0.05, 0.05, 0.04)
        self.assertEqual(tuple(round(x, 9) for x in mx.combine(base, knobs)), tuple(round(x, 9) for x in base))

    def test_matchups(self):
        self.assertIn("bowler", mx.matchup_text("slo", "R"))
        self.assertIn("batter", mx.matchup_text("slo", "L"))
        self.assertEqual(mx.matchup_text("pace_r", "L"), "neutral")

    def test_situational_field_and_plan_counterplay(self):
        base = (0.35, 0.35, 0.06, 0.01, 0.11, 0.06, 0.05, 0.01)
        def eval_case(**kw):
            defaults = dict(aggression="balanced", plan="mix", field="balanced", bowl_style="pace_r",
                            bat_hand="R", pitch="slow", phase=1, innings=0, dew="none",
                            bat_form=None, bowl_form=None, baseline_pitch="slow",
                            balls_faced=10, batter_role="anchor", repeat_plan=False)
            defaults.update(kw)
            p = mx.combine(base, mx.modifiers(**defaults))
            rpb = p[1] + 2 * p[2] + 3 * p[3] + 4 * p[4] + 6 * p[5] + p[7]
            return rpb, p[6]

        # Attacking field hunts new batters & tailenders more than set batters, and leaks boundaries vs set batters
        r_att_new, w_att_new = eval_case(field="attacking", balls_faced=2)
        r_att_set, w_att_set = eval_case(field="attacking", balls_faced=20)
        self.assertGreater(w_att_new, w_att_set)
        self.assertGreater(r_att_set, r_att_new)

        # Powerplay field restriction: defensive field cannot save boundaries like it does in middle overs
        r_def_pp, _ = eval_case(field="defensive", phase=0, balls_faced=18)
        r_def_mid, _ = eval_case(field="defensive", phase=1, balls_faced=18)
        self.assertGreater(r_def_pp, r_def_mid)

        # Wide plan slows down sloggers relative to balanced batters
        r_wide_hit, _ = eval_case(plan="wide", aggression="hit_out", balls_faced=18)
        r_mix_hit, _ = eval_case(plan="mix", aggression="hit_out", balls_faced=18)
        self.assertLess(r_wide_hit, r_mix_hit)

        # Repeating a non-mix plan against a settled batter loses edge (more runs, fewer wickets)
        r_fresh, w_fresh = eval_case(plan="stumps", balls_faced=16, repeat_plan=False)
        r_rep, w_rep = eval_case(plan="stumps", balls_faced=16, repeat_plan=True)
        self.assertGreater(r_rep, r_fresh)
        self.assertLess(w_rep, w_fresh)

    def test_tailender_promotion_does_not_upgrade_batting_skill(self):
        from cricket_captain.ballmodel import LEGAL, RUNS, WICKET
        from cricket_captain.tournament import cup_model
        m = cup_model()
        bumrah = m.base_probs("JJ Bumrah", "K Rabada", 1, 1, 5, 0, bowl_is_spin=False)
        jadeja = m.base_probs("RA Jadeja", "K Rabada", 1, 1, 5, 0, bowl_is_spin=False)
        sr = lambda p: 100 * sum(p[k] * RUNS[LEGAL[k]] for k in range(len(LEGAL)))
        self.assertLess(sr(bumrah), sr(jadeja) - 20.0)
        self.assertGreater(bumrah[WICKET], jadeja[WICKET])


class Play(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lobby = game.Lobby("wc24-final", seed=3)
        cls.sc = cls.lobby.scenario

    def teams(self):
        return (game.make_team(self.sc.human, self.sc.real_xi["India"]),
                game.make_team(self.sc.opponent, self.sc.real_xi["South Africa"]))

    def test_scoring_is_calibrated_to_the_tournament(self):
        # Real full-member matches at the 2024 World Cup averaged 145 in the first innings.
        ind, sa = self.teams()
        runs = []
        for i in range(150):
            m = Match(self.lobby.model, ind if i % 2 else sa, sa if i % 2 else ind, seed=f"t:{i}")
            m.play({"IND": DefaultCaptain(), "SA": DefaultCaptain()})
            runs.append(m.innings[0].runs)
        self.assertTrue(125 <= statistics.mean(runs) <= 165, statistics.mean(runs))

    def test_orders_are_followed_and_illegal_plans_fall_back(self):
        ind, sa = self.teams()
        orders = {"IND": Orders(order=list(ind.players), bowling_plan={0: "JJ Bumrah", 1: "JJ Bumrah"},
                                plan={"JJ Bumrah": "short"})}
        m = Match(self.lobby.model, sa, ind, seed="o", orders=orders)
        cap = OrdersCaptain("IND")
        m.play({"IND": cap, "SA": DefaultCaptain()}, stop_at_over_end=True)
        self.assertEqual(m.innings[0].overs_log[0]["bowler"], "JJ Bumrah")
        m.play({"IND": cap, "SA": DefaultCaptain()}, stop_at_over_end=True)
        self.assertNotEqual(m.innings[0].overs_log[1]["bowler"], "JJ Bumrah")
        self.assertEqual(cap.fallbacks[0][2], "JJ Bumrah")

    def test_captains_cannot_see_hidden_form(self):
        ind, sa = self.teams()
        m = Match(self.lobby.model, ind, sa, seed="f")
        m.form["JJ Bumrah"] = (1.0, 3.0)
        a = m.ball_probs("Q de Kock", "JJ Bumrah", visible=True)
        b = m.ball_probs("Q de Kock", "JJ Bumrah")
        self.assertNotEqual(a, b)
        m2 = Match(self.lobby.model, ind, sa, seed="f", form=False)
        self.assertEqual(a, m2.ball_probs("Q de Kock", "JJ Bumrah", visible=True))

    def test_mid_over_command_changes_the_next_ball(self):
        ind, sa = self.teams()
        m = Match(self.lobby.model, ind, sa, seed="c")
        m.play({"IND": DefaultCaptain(), "SA": DefaultCaptain()}, max_balls=2)
        striker = m.inn.striker
        m.command("IND", aggression={striker: "block"})
        self.assertEqual(m.inn.aggression[striker], "block")
        with self.assertRaises(ValueError):
            m.command("SA", aggression={striker: "attack"})


def human_bowling_game(seed=5):
    lob = game.Lobby("wc24-final", seed=seed)
    lob.check_sheet(lob.scenario.real_xi["India"], {}, {})
    toss = lob.do_toss("heads")
    g = lob.start("bowl") if toss["won"] else lob.start()
    assert g.match.inn.bowling.short == "IND"   # slow pitch, no dew: South Africa bat if they win
    return g


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS)
        game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS = 12, 30

    @classmethod
    def tearDownClass(cls):
        game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS = cls.saved

    def test_synced_dice_tie_options_together(self):
        # Different opening bowlers, same synced seed: the futures stay strongly correlated,
        # which is what lets the report measure small differences between options.
        g = human_bowling_game()
        caps = g.rollout_captains()

        def runs(i, synced, bowler):
            c = g.match.clone(seed=f"s{i}", synced=synced)
            c.decide("bowling", bowler=bowler, plan="mix", field="balanced")
            c.play(caps, max_balls=18)
            return c.inn.runs

        corr = {}
        for synced in (False, True):
            a = [runs(i, synced, "JJ Bumrah") for i in range(150)]
            b = [runs(i, synced, "Arshdeep Singh") for i in range(150)]
            corr[synced] = statistics.correlation(a, b)
        self.assertGreater(corr[True], corr[False] + 0.2, corr)
        self.assertEqual(runs(1, True, "JJ Bumrah"), runs(1, True, "JJ Bumrah"))

    def test_settled_and_forced_calls_are_not_graded(self):
        g = human_bowling_game()
        entry = {"kind": "bowling", "innings": 1, "over": 0, "ball": 0,
                 "snapshot": g.match.clone(), "choice": "JJ Bumrah"}
        g.winprob = [{"innings": 1, "ball": 0, "x": 0, "p": 0.99}]
        self.assertEqual(game.grade(g, entry)["verdict"], "settled")
        g.winprob = [{"innings": 1, "ball": 0, "x": 0, "p": 0.5}]
        r = game.grade(g, entry)
        self.assertIn(r["verdict"], ("good", "costly", "close"))
        self.assertNotEqual(r["alt"], "JJ Bumrah")
        if r["verdict"] == "costly":
            self.assertGreater(r["gain"], max(game.MIN_EFFECT, game.NOISE_MULT * r["gain_se"]))

    def test_paired_difference(self):
        mean, se = game.paired([1, 1, 0, 1], [1, 0, 0, 1])
        self.assertAlmostEqual(mean, 0.25)
        self.assertAlmostEqual(se, 0.25)

    def test_a_level_chosen_at_a_wicket_call_lasts_beyond_the_over(self):
        lob = game.Lobby("wc24-final", seed=9)
        lob.check_sheet(lob.scenario.real_xi["India"], {}, {})
        toss = lob.do_toss("heads")
        g = lob.start("bat") if toss["won"] else lob.start()
        while g.play(until="call") != "call":
            pass
        batter = g.match.inn.yet_to_bat[-1]
        g.pick_batter(batter, "hit_out")
        self.assertEqual(g.orders.aggression[batter], "hit_out")
        g.play(until="over")
        g.play(balls=1)                       # the next over's batting decision has been made
        if batter in (g.match.inn.striker, g.match.inn.non_striker):
            self.assertEqual(g.match.inn.aggression[batter], "hit_out")

    def test_report_counts_every_call_once(self):
        g = human_bowling_game(seed=6)
        while (r := g.play(until="call")) != "end":
            if r == "call":
                g.pick_batter(g.match.inn.yet_to_bat[0])
        rep = g.build_report()
        self.assertTrue(rep["ready"])
        self.assertEqual(sum(rep["counts"].values()), rep["n_calls"])
        self.assertGreater(rep["n_calls"], 10)
        for c in rep["costly_calls"]:
            self.assertGreater(c["gain"], game.MIN_EFFECT)
        for c in rep["good_calls"]:
            self.assertGreater(c["margin"], game.MIN_EFFECT)
            self.assertLessEqual(c["gain"], c["gain_se"])


if __name__ == "__main__":
    unittest.main()
