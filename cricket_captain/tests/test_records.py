"""Publishable records: run folders, match records, web-match archive."""

import json
import pathlib
import tempfile
import unittest

from cricket_captain import game, records
from cricket_captain import llm_captain as L


class RunFolder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = pathlib.Path(tempfile.mkdtemp())
        cls.summary, _ = L.run_cups(L.RandomPolicy(5), cups=2, seed=70, out_dir=cls.dir)
        cls.manifest = json.load(open(cls.dir / "manifest.json"))
        cls.decisions = records.read_jsonl_gz(cls.dir / "decisions.jsonl.gz")
        cls.matches = records.read_jsonl_gz(cls.dir / "matches.jsonl.gz")

    def test_manifest_says_who_played_and_with_what(self):
        m = self.manifest
        self.assertEqual(m["captain"]["label"], L.RandomPolicy.name)
        self.assertEqual(m["seeds"], [70, 71])
        self.assertTrue(m["simulator_version"])
        self.assertIn("commit", m["code"])
        self.assertEqual(m["counts"], {"decisions": len(self.decisions), "matches": 30, "cups": 2})

    def test_every_decision_is_attributed_to_a_match(self):
        ids = {r["match_id"] for r in self.matches}
        for d in self.decisions:
            self.assertEqual(d["run_id"], self.manifest["run_id"])
            self.assertEqual(d["captain"], L.RandomPolicy.name)
            self.assertIn(d["match_id"], ids)
            self.assertTrue(d["messages"] and "reply" in d)
            if d["kind"] in ("bowling", "batting", "new_batter"):
                self.assertEqual(len(d["score"]), 2)
        india = [r for r in self.matches if "IND" in r["teams"]]
        self.assertTrue(all(r["decisions"] > 0 for r in india))
        self.assertTrue(all(r["decisions"] == 0 for r in self.matches if "IND" not in r["teams"]))
        self.assertTrue(all(r["captains"]["IND"] == L.RandomPolicy.name for r in india))

    def test_scorecards_add_up_in_every_match(self):
        for r in self.matches:
            self.assertEqual(len(r["teams"]), 2)
            for inn in r["innings"]:
                batted = [c for c in inn["batting_card"] if c["dismissal"] != "did not bat"]
                self.assertEqual(sum(c["runs"] for c in batted) + inn["extras"], inn["runs"])
                self.assertEqual(sum(b["balls"] for b in inn["bowling_card"]), inn["legal_balls"])
                self.assertEqual(sum(c["dismissal"] != "not out" for c in batted), inn["wickets"])
                legal = [d for d in r["deliveries"] if d["innings"] == inn["number"] and d["outcome"] not in ("wd", "nb")]
                self.assertEqual(len(legal), inn["legal_balls"])
            self.assertTrue(r["final_result"])

    def test_the_run_rebuilds_from_its_decisions(self):
        again, _ = L.replay(self.dir / "decisions.jsonl.gz", cups=2, seed=70)
        self.assertEqual(again["cup_results"], self.summary["cup_results"])


class WinChance(unittest.TestCase):
    def test_curve_is_recorded_without_changing_the_matches(self):
        plain, _ = L.run_cups(L.RulesPolicy(), cups=1, seed=81)
        d = pathlib.Path(tempfile.mkdtemp())
        measured, _ = L.run_cups(L.RulesPolicy(), cups=1, seed=81, win_chance=10, out_dir=d)
        self.assertEqual(plain["cup_results"], measured["cup_results"])
        matches = records.read_jsonl_gz(d / "matches.jsonl.gz")
        for r in matches:
            if "IND" not in r["teams"]:
                self.assertIsNone(r["win_chance"])
                continue
            curve = r["win_chance"]["by_over"]
            self.assertEqual(curve[0]["over"], 0)
            self.assertTrue(all(0 <= c["p"] <= 1 for c in curve))
            last = curve[-1]
            self.assertTrue(last["final"])
            self.assertEqual(last["p"], 1.0 if r["winner"] == "IND" else (0.5 if r["winner"] == "tie" else 0.0))


class WebArchive(unittest.TestCase):
    def test_a_finished_web_match_is_saved(self):
        saved, game.ARCHIVE_DIR = game.ARCHIVE_DIR, tempfile.mkdtemp()
        try:
            lob = game.Lobby("wc24-final", seed=4)
            lob.check_sheet(lob.scenario.real_xi["India"], {}, {})
            toss = lob.do_toss("heads")
            g = lob.start("bat") if toss["won"] else lob.start()
            while (r := g.play(until="call")) != "end":
                if r == "call":
                    g.pick_batter(g.match.inn.yet_to_bat[0])
            files = list(pathlib.Path(game.ARCHIVE_DIR).glob("*.json"))
            self.assertEqual(len(files), 1)
            rec = json.load(open(files[0]))
            self.assertEqual(rec["captains"]["IND"], "person (web game)")
            self.assertEqual(rec["final_result"] if "final_result" in rec else rec["result"], g.match.result)
            self.assertTrue(rec["human_decisions"])
            self.assertTrue(rec["deliveries"])
            g.play(until="end")                    # finishing again must not save twice
            self.assertEqual(len(list(pathlib.Path(game.ARCHIVE_DIR).glob("*.json"))), 1)
        finally:
            game.ARCHIVE_DIR = saved


if __name__ == "__main__":
    unittest.main()
