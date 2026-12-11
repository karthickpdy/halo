"""Unit tests for ValueModel and cross-fitted Expert Iteration data generation."""

import pathlib
import tempfile
import unittest

from cricket_captain import exit_data as EX
from cricket_captain import squads
from cricket_captain import tournament as T
from cricket_captain.engine import DefaultCaptain, Match
from cricket_captain.value_model import ValueModel, fit_value_model


class ValueModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.cup_model()
        cls.vm = fit_value_model(cls.model, n_matches=80, seed0=4100)

    def test_predict_bounds_and_terminal_states(self):
        ind = T.make_team(squads.INDIA_2024, T.ai_pick_xi(squads.INDIA_2024, self.model, "slow"))
        sa = T.make_team(squads.SOUTH_AFRICA_2024, T.ai_pick_xi(squads.SOUTH_AFRICA_2024, self.model, "slow"))
        m = Match(self.model, ind, sa, seed="vm-test", pitch="slow")
        p0 = self.vm.predict(m, "IND")
        self.assertTrue(0.0 < p0 < 1.0)
        self.assertAlmostEqual(p0 + self.vm.predict(m, "SA"), 1.0, places=9)
        m.play({"IND": DefaultCaptain(), "SA": DefaultCaptain()})
        p_end = self.vm.predict(m, "IND")
        expected = 0.5 if m.winner == "tie" else (1.0 if m.winner == "IND" else 0.0)
        self.assertEqual(p_end, expected)

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "vm.json"
            self.vm.save(path)
            loaded = ValueModel.load(path, model=self.model)
            self.assertEqual(loaded.w1, self.vm.w1)
            self.assertEqual(loaded.w2, self.vm.w2)


class ExitDataTests(unittest.TestCase):
    def test_cross_fit_gating_accepts_confirmed_keeps_agreement_drops_ambiguous(self):
        a = ("bowling", "JJ Bumrah", "mix", "balanced")
        b = ("bowling", "JJ Bumrah", "stumps", "attacking")
        self.assertEqual(EX.classify_confirmation(a, a, 0.0, 0.0), (a, "anchor"))
        self.assertEqual(EX.classify_confirmation(b, a, 0.05, 0.02), (b, "search"))
        self.assertEqual(EX.classify_confirmation(b, a, 0.002, 0.02), (a, "anchor"))
        self.assertEqual(EX.classify_confirmation(b, a, 0.02, 0.02), (None, "dropped"))

    def test_dedup_and_mix_enforces_exclusions_and_balance(self):
        def row(prompt_text, reply, source, kind="bowling", gain=0.0):
            return {
                "prompt": [
                    {"role": "system", "content": "sys"},
                    {"role": "user", "content": prompt_text},
                    {"role": "assistant", "content": reply},
                ],
                "meta": {"kind": kind, "source": source, "gain_over_anchor": gain},
            }

        rows = [
            row("p1", '{"bowler":"A"}', "search", gain=0.04),
            row("p1", '{"bowler":"A"}', "search", gain=0.03),
            row("p1", '{"bowler":"B"}', "anchor", gain=0.0),
            row("p2", '{"bowler":"C"}', "search", gain=0.05),
            row("p_eval", '{"bowler":"X"}', "search", gain=0.09),
            row("a1", '{"bowler":"D"}', "anchor"),
            row("a2", '{"bowler":"E"}', "anchor"),
            row("a3", '{"bowler":"F"}', "anchor"),
            row("a4", '{"bowler":"G"}', "anchor"),
            row("xi1", '{"xi":[]}', "real_xi", kind="xi"),
        ]
        mixed, stats = EX.dedup_and_mix(rows, exclude_prompts={"p_eval"}, search_share=0.5, seed=0)
        users = [EX._user_text(r["prompt"]) for r in mixed]
        self.assertNotIn("p_eval", users)
        self.assertEqual(len(users), len(set(users)))
        self.assertIn("xi1", users)
        self.assertEqual(stats["search_rows"], 2)
        self.assertEqual(stats["final_rows"], 5)   # 2 search + 2 in-match anchor + 1 xi
        self.assertEqual(stats["final_inmatch_search_share"], 0.5)


if __name__ == "__main__":
    unittest.main()
