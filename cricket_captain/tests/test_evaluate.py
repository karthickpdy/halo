"""The eval command: held-out moments rebuilt exactly and scored against the AI captain."""

import json
import pathlib
import tempfile
import unittest

from cricket_captain import evaluate as E
from cricket_captain import llm_captain as L


class Eval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = pathlib.Path(tempfile.mkdtemp())
        cls.meta = E.build(cups=2, rate=0.15, train_files=[], out=cls.dir)
        cls.moments = cls.dir / "moments.jsonl"

    def test_moments_are_unique_and_in_match(self):
        rows = [json.loads(line) for line in open(self.moments)]
        self.assertGreater(len(rows), 10)
        texts = [r["messages"][-1]["content"] for r in rows]
        self.assertEqual(len(texts), len(set(texts)))
        self.assertTrue(all(r["kind"] in ("bowling", "batting", "new_batter") for r in rows))

    def test_the_ai_captain_scores_zero_and_other_calls_are_measured(self):
        rules = E.summarize(E.score_model(L.RulesPolicy(), 0, self.moments))
        self.assertEqual(rules["points_gained_per_decision"]["mean"], 0.0)
        self.assertEqual(rules["same_as_rules"], 1.0)
        # Random answers differ from the AI captain and get a measured gain or loss with a standard error.
        # The sign needs hundreds of moments (decision quality: -0.43 +- 0.17 points over ~400); this set is ~40.
        rows = E.score_model(L.RandomPolicy(1), 0, self.moments)
        rnd = E.summarize(rows)
        self.assertLess(rnd["same_as_rules"], 0.5)
        self.assertGreater(rnd["points_gained_per_decision"]["se"], 0)
        differing = [r for r in rows if not r["same_as_rules"]]
        # a settled position can leave both calls winning every playout (spread 0); most positions are live
        self.assertGreater(sum(r["gain_se"] > 0 for r in differing), len(differing) / 2)

    def test_a_changed_position_is_refused(self):
        rows = [json.loads(line) for line in open(self.moments)]
        rows[0]["messages"][-1]["content"] += " (edited)"
        bad = self.dir / "bad.jsonl"
        with open(bad, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        with self.assertRaises(L.ReplayMismatch):
            E.score_model(L.RulesPolicy(), 0, bad)


if __name__ == "__main__":
    unittest.main()
