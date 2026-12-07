"""Engine, model and rules tests. Run from the repo root:

    python3 -m unittest discover -s cricket_captain/tests -t .
"""

import random
import unittest

from cricket_captain import cricsheet, presets
from cricket_captain.ballmodel import LEGAL, RUNS, BallModel, phase_of
from cricket_captain.engine import DefaultCaptain, win_probability

FINAL_2021 = "1254117"
FINAL_2023 = "1370353"


class Data(unittest.TestCase):
    def test_parser_reproduces_real_scores(self):
        rec = cricsheet.find(cricsheet.load_matches(), FINAL_2021)
        self.assertEqual([(i.runs, i.wickets) for i in rec.innings], [(192, 3), (165, 9)])
        self.assertEqual(rec.innings[1].bowler_by_over()[10], "SN Thakur")

    def test_rain_reduced_target_is_read(self):
        rec = cricsheet.find(cricsheet.load_matches(), FINAL_2023)
        self.assertEqual((rec.innings[1].target_runs, rec.innings[1].target_overs), (171, 15))


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = BallModel(cricsheet.load_matches(), "2021-10-15")

    def test_no_future_data(self):
        # Thakur bowled 4 overs in the final itself; none of them may be in his card.
        before = [m for m in cricsheet.load_matches() if self.model.window_start <= m.date < "2021-10-15"]
        legal = sum(1 for m in before for i in m.innings for b in i.balls
                    if b.bowler == "SN Thakur" and not (b.wide or b.noball))
        self.assertEqual(self.model.balls_bowled["SN Thakur"], legal)
        self.assertEqual(self.model.n_matches, len(before))

    def test_probabilities_sum_to_one(self):
        for intent in ("defend", "normal", "attack", "all_out"):
            p = self.model.legal_probs("MS Dhoni", "SP Narine", 1, 2, 6, 3, intent, "defensive")
            self.assertAlmostEqual(sum(p), 1.0, places=9)

    def test_unknown_player_is_position_average(self):
        a = self.model.legal_probs("Nobody A", "SP Narine", 0, 1, 9, 0)
        b = self.model.legal_probs("Nobody B", "SP Narine", 0, 1, 9, 0)
        self.assertEqual(a, b)

    def test_tailender_scores_slower_than_opener(self):
        top = self.model.expected("Nobody", "", 0, 1, 1, 30)[0]
        tail = self.model.expected("Nobody", "", 0, 1, 10, 30)[0]
        self.assertLess(tail, top)

    def test_aggression_trades_runs_for_wickets(self):
        d = self.model.expected("RD Gaikwad", "SP Narine", 0, 1, 1, 20, "defend")
        a = self.model.expected("RD Gaikwad", "SP Narine", 0, 1, 1, 20, "all_out")
        self.assertGreater(a[0], d[0])
        self.assertGreater(a[1], d[1])

    def test_sampler_matches_probabilities(self):
        rng = random.Random(1)
        args = ("MS Dhoni", "LH Ferguson", 0, 2, 6, 12)
        p = self.model.legal_probs(*args)
        n = 40000
        mean = sum(RUNS[self.model.sample_legal(rng, *args)] for _ in range(n)) / n
        self.assertAlmostEqual(mean, sum(p[k] * RUNS[LEGAL[k]] for k in range(8)), delta=0.03)

    def test_phase_boundaries(self):
        self.assertEqual([phase_of(o) for o in (0, 5, 6, 15, 16, 19)], [0, 0, 1, 1, 2, 2])
        self.assertEqual([phase_of(o, 15) for o in (4, 5, 11, 12)], [0, 1, 1, 2])


class Rules(unittest.TestCase):
    def new_match(self, seed=0):
        match, caps, _ = presets.build(FINAL_2021, seed=seed)
        return match, caps

    def test_full_match_respects_bowling_rules(self):
        for seed in range(25):
            match, _ = self.new_match(seed)
            caps = {t: DefaultCaptain() for t in match.teams}
            match.play(caps)
            self.assertIsNotNone(match.result)
            for inn in match.innings:
                self.assertLessEqual(inn.legal, inn.overs * 6)
                self.assertLessEqual(inn.wickets, 10)
                bowlers = [o["bowler"] for o in inn.overs_log]
                for a, b in zip(bowlers, bowlers[1:]):
                    self.assertNotEqual(a, b, "a bowler bowled consecutive overs")
                for card in inn.bowl_cards.values():
                    self.assertLessEqual(card.balls, inn.quota * 6)
                self.assertEqual(inn.runs, sum(c.runs for c in inn.cards.values()) + inn.extras)

    def test_chase_stops_when_target_reached(self):
        for seed in range(25):
            match, caps = self.new_match(seed)
            match.play(caps)
            second = match.innings[1]
            if second.runs >= second.target:
                self.assertEqual(match.winner, second.batting.short)
                self.assertLess(second.runs - second.target, 7)

    def test_illegal_bowler_is_refused(self):
        match, caps = self.new_match()
        with self.assertRaises(ValueError):
            match.decide("bowling", bowler="DL Chahar", field="attacking")   # CSK bat first
        match.decide("bowling", bowler="Shakib Al Hasan", field="attacking")
        match.decide("batting", intent="normal")
        while match.inn.legal < 6:
            if match.decision():
                caps[match.decision()[1]].decide(match, match.decision()[0])
            else:
                match.step()
        while match.decision() and match.decision()[0] != "bowling":
            caps[match.decision()[1]].decide(match, match.decision()[0])
        with self.assertRaises(ValueError):
            match.decide("bowling", bowler=match.inn.last_bowler, field="balanced")
        with self.assertRaises(ValueError):
            match.decide("bowling", bowler="MS Dhoni", field="balanced")   # opponent player
        with self.assertRaises(ValueError):
            match.decide("batting", intent="normal")                       # wrong order

    def test_same_seed_same_match(self):
        a, ca = self.new_match(7)
        b, cb = self.new_match(7)
        a.play(ca)
        b.play(cb)
        self.assertEqual([e.text for e in a.events], [e.text for e in b.events])

    def test_rain_reduced_match_uses_revised_target_and_quota(self):
        match, caps, _ = presets.build(FINAL_2023, seed=3)
        match.play(caps)
        second = match.innings[1]
        self.assertEqual((second.overs, second.target, second.quota), (15, 171, 3))

    def test_win_probability_bounds_and_clone_isolation(self):
        match, _ = self.new_match(1)
        before = len(match.events)
        p = win_probability(match, "CSK", n=40)
        self.assertTrue(0.0 <= p <= 1.0)
        self.assertEqual(len(match.events), before)
        self.assertEqual(match.inn.runs, 0)

    def test_stop_for_human_side(self):
        match, _ = self.new_match(2)
        caps = {t: DefaultCaptain() for t in match.teams}
        d = match.play(caps, stop_for={"KKR"})
        self.assertEqual(d, ("bowling", "KKR"))


class Teams(unittest.TestCase):
    def test_team_build(self):
        match, _, _ = presets.build(FINAL_2021)
        csk = match.teams["CSK"]
        self.assertEqual(csk.players[0], "RD Gaikwad")
        self.assertIn("SN Thakur", csk.bowlers)
        self.assertEqual(csk.keeper, "MS Dhoni")

    def test_presets_list_csk_finals(self):
        ids = [p["id"] for p in presets.preset_list()]
        self.assertIn(FINAL_2021, ids)
        self.assertEqual(len(ids), 10)


if __name__ == "__main__":
    unittest.main()
