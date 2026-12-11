import unittest

from cricket_captain import focus_data as fd


def ex(user, reply, source="rules", kind="bowling", gain=0.0):
    return ([{"role": "user", "content": user}, {"role": "assistant", "content": reply}],
            {"source": source, "kind": kind, "gain_over_rules": gain})


class DedupTest(unittest.TestCase):
    def test_majority_then_rules_on_tie(self):
        out = fd.dedup([ex("p", "A", "search"), ex("p", "A", "search"), ex("p", "B")])
        self.assertEqual([p[-1]["content"] for p, _ in out], ["A"])
        out = fd.dedup([ex("q", "A", "search"), ex("q", "B")])
        self.assertEqual([p[-1]["content"] for p, _ in out], ["B"])


class BuildTest(unittest.TestCase):
    def test_share_and_exclusion(self):
        examples = [ex(f"s{i}", "S", "search", gain=0.05) for i in range(4)] + [ex(f"r{i}", "R") for i in range(20)]
        original = fd.load
        self.addCleanup(setattr, fd, "load", original)
        fd.load = lambda folder, split: examples
        rows, stats = fd.build(["x"], exclude={"s0", "r0"}, share=0.5, seed=1)
        users = [r["prompt"][0]["content"] for r in rows]
        self.assertEqual((stats["search_rows"], stats["standard_rows_used"]), (3, 3))
        self.assertNotIn("s0", users)
        self.assertNotIn("r0", users)


if __name__ == "__main__":
    unittest.main()
