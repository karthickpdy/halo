import json
import unittest
from unittest.mock import patch

from cricket_captain import rl_preferences as rp


class Preferences(unittest.TestCase):
    def test_confirmed_tiers_preserve_equivalent_actions(self):
        raw = {"a": 0, "b": 4, "c": 4}
        high = [1] * 60 + [0] * 40
        outcomes = {"a": [0] * 100, "b": high, "c": high}
        self.assertEqual(rp.confirmed_tiers(raw, outcomes, 1), {"a": 0, "b": 1, "c": 1})

    def test_fresh_reversal_and_statistical_noise_both_tie(self):
        raw = {"a": 0, "b": 3}
        a = [0, 1] * 50
        for b in ([0] * 100, [1, 0] * 48 + [1] * 4):
            self.assertEqual(rp.confirmed_tiers(raw, {"a": a, "b": b}, 1), {"a": 0, "b": 0})

    def test_weak_middle_action_cannot_imply_an_unsupported_order(self):
        raw = {"a": 0, "b": 0.75, "c": 1.5}
        outs = {"a": [0] * 100, "b": [0.5] * 100, "c": [1] * 100}
        self.assertEqual(set(rp.confirmed_tiers(raw, outs, 1).values()), {0})

    def test_duplicate_legal_actions_share_credit_and_invalid_ranks_last(self):
        moves = [["bowling", "A", "mix", "balanced"], ["bowling", "B", "mix", "balanced"]]
        actions = [moves[0], moves[1], moves[1], None]
        messages = [{"role": "user", "content": "pick a bowler"}]
        row = {"prompt": messages, "meta": {"actions": actions}, "rewards": [-21, 0, 0, -20],
               "completions": [[{"role": "assistant", "content": json.dumps(a)}] for a in actions]}
        scorer = rp.Confirmation(3000, {}, [], 100, 1)
        with patch.object(rp.dq, "outcomes", side_effect=[[0] * 100, [1] * 100]) as simulations:
            got = scorer.score({"row": row}, messages, {"match": None})
        self.assertEqual(simulations.call_count, 2)
        self.assertEqual(got["rewards"], [0, 1, 1, -1])
        self.assertEqual(got["meta"]["raw_rewards"], row["rewards"])
        self.assertEqual(got["completions"], row["completions"])

    def test_entirely_invalid_or_duplicate_group_needs_no_simulation(self):
        for keys, expected in (([None, None], [-1, -1]), ([["batting", []]] * 2, [0, 0])):
            row = {"prompt": [], "rewards": [0, 0], "meta": {"actions": keys}, "completions": [[], []]}
            scorer = rp.Confirmation(3000, {}, [], 100, 1)
            with patch.object(rp.dq, "outcomes", side_effect=AssertionError):
                self.assertEqual(scorer.score({"row": row}, [], {"match": None})["rewards"], expected)
