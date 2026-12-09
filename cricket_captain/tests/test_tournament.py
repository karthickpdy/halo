"""The 2024 World Cup from the Super 8."""

import statistics
import unittest

from cricket_captain import game, squads
from cricket_captain import tournament as T


class Structure(unittest.TestCase):
    def test_a_whole_cup_is_consistent_and_repeatable(self):
        cup = T.play_cup(seed=11)
        self.assertEqual(len(cup.results), len(T.FIXTURES))
        for g, teams in T.GROUPS.items():
            table = cup.standings(g)
            self.assertEqual(sum(r["pts"] for r in table), 12)          # six matches, two points each
            self.assertEqual({r["team"] for r in table}, set(teams))
            self.assertEqual(cup.slots[f"1st {g}"], table[0]["team"])
            self.assertEqual(cup.slots[f"2nd {g}"], table[1]["team"])
        sf1, sf2, final = (cup.results[k] for k in ("sf-1", "sf-2", "final"))
        self.assertEqual({final["a"], final["b"]}, {sf1["winner"], sf2["winner"]})
        self.assertEqual(cup.champion, final["winner"])
        again = T.play_cup(seed=11)
        self.assertEqual({k: r["text"] for k, r in cup.results.items()},
                         {k: r["text"] for k, r in again.results.items()})

    def test_bowled_out_sides_count_full_overs_in_net_run_rate(self):
        cup = T.Cup(seed=3)
        fx = cup.advance()
        while fx is not None:
            m = cup.play_auto(fx)
            r = cup.results[fx.id]
            for inn in m.innings:
                expect = 120 if inn.wickets >= 10 else inn.legal
                self.assertEqual(r["balls_for_nrr"][inn.batting.short], expect)
            fx = cup.advance()

    def test_super_over_produces_a_winner(self):
        cup = T.Cup(seed=5)
        fx = T.FIXTURES[0]
        m = cup.play_auto(fx)
        winner, line = cup.super_over(fx, m)
        self.assertIn(winner, cup.teams(fx))
        self.assertTrue(line)

    def test_unknown_specialist_batters_are_picked_as_average_players(self):
        model = T.cup_model()
        afg = squads.AFGHANISTAN_2024
        self.assertEqual(model.balls_batted.get("Ibrahim Zadran", 0), 0)
        self.assertGreater(game.bat_value(model, afg.get("Ibrahim Zadran")), -5)
        self.assertIn("Ibrahim Zadran", game.ai_pick_xi(afg, model, "flat"))


class Realism(unittest.TestCase):
    def test_scoring_matches_the_real_super_8(self):
        # Real Super 8 and knockout first innings averaged 164 (11 matches on Cricsheet).
        firsts = []
        for s in range(40):
            cup = T.play_cup(seed=200 + s)
            firsts += [r["runs"][r["batting_first"]] for r in cup.results.values()]
        self.assertTrue(145 <= statistics.mean(firsts) <= 180, statistics.mean(firsts))


class HumanMatch(unittest.TestCase):
    def test_the_human_sides_match_is_recorded_through_the_lobby(self):
        cup = T.Cup(seed=8)
        fx = cup.advance()
        self.assertIn("IND", cup.teams(fx))
        self.assertTrue(all(cup.results.get(f.id) for f in T.FIXTURES[:T.FIXTURES.index(fx)]))
        lob = game.Lobby(cup.scenario(fx), seed=cup.match_seed(fx), model=cup.model,
                         on_end=lambda m: cup.record(fx, m), cup=(cup, fx.id))
        lob.check_sheet(lob.suggested_xi, {}, {})
        toss = lob.do_toss("heads")
        g = lob.start("bat") if toss["won"] else lob.start()
        while (r := g.play(until="call")) != "end":
            if r == "call":
                g.pick_batter(g.match.inn.yet_to_bat[0])
        res = cup.results[fx.id]
        self.assertIn(res["winner"], cup.teams(fx))
        if g.match.winner != "tie":
            self.assertEqual(res["winner"], g.match.winner)
        nxt = cup.advance()
        self.assertTrue(nxt is None or "IND" in cup.teams(nxt))


if __name__ == "__main__":
    unittest.main()
