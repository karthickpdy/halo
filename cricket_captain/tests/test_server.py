"""Drive the web game through its HTTP API, as the browser does."""

import json
import threading
import time
import unittest
import urllib.error
import urllib.request

from cricket_captain import game, server


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS)
        game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS = 12, 30     # keep background grading quick
        cls.httpd = server.serve("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        game.RANK_ROLLOUTS, game.CONFIRM_ROLLOUTS = cls.saved

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def start(self, seed, call="heads", choice="bat"):
        code, lb = self.post("/api/lobby", {"seed": seed})
        self.assertEqual(code, 200, lb)
        code, toss = self.post("/api/toss", {"lobby": lb["lobby"], "xi": lb["real_xi"], "call": call})
        self.assertEqual(code, 200, toss)
        self.assertEqual(len(toss["their_xi"]), 11)
        code, s = self.post("/api/start", {"lobby": lb["lobby"], "choice": choice if toss["won"] else None})
        self.assertEqual(code, 200, s)
        return lb, s

    def test_team_sheet_rules(self):
        code, lb = self.post("/api/lobby", {"seed": 1})
        self.assertEqual(len(lb["you"]["players"]), 15)
        self.assertEqual(len(lb["them"]["players"]), 15)
        no_keeper = [n for n in lb["real_xi"] if n != "RR Pant"] + ["YBK Jaiswal"]
        code, err = self.post("/api/toss", {"lobby": lb["lobby"], "xi": no_keeper, "call": "heads"})
        self.assertEqual(code, 400)
        self.assertIn("wicketkeeper", err["error"])
        code, err = self.post("/api/toss", {"lobby": lb["lobby"], "xi": lb["real_xi"][:10], "call": "heads"})
        self.assertEqual(code, 400)

    def test_full_match_with_orders_and_report(self):
        lb, s = self.start(seed=4)
        gid = s["id"]
        changed = False
        for _ in range(400):
            if s["result"]:
                break
            if s["call"]:
                opt = s["call"]["options"][-1]
                code, s = self.post("/api/pick", {"id": gid, "batter": opt["name"], "aggression": "attack"})
                self.assertEqual(code, 200, s)
                continue
            live = s["live"]
            if live and not changed:
                if live["human_batting"]:
                    b = live["crease"][0]["name"]
                    code, s = self.post("/api/orders", {"id": gid, "aggression": {b: "hit_out"}})
                    self.assertEqual(code, 200, s)
                    self.assertEqual(s["live"]["crease"][0]["aggression"], "hit_out")
                else:
                    ok = [r["name"] for r in live["roster"] if not r["status"]]
                    code, s = self.post("/api/orders", {"id": gid, "bowling_plan": {str(live["next_over"]): ok[0]},
                                                        "plan": {ok[0]: "short"}})
                    self.assertEqual(code, 200, s)
                    self.assertEqual(s["live"]["planned"], ok[0])
                changed = True
            code, s = self.post("/api/play", {"id": gid, "until": "over"})
            self.assertEqual(code, 200, s)
        self.assertIsNotNone(s["result"])
        self.assertIn(s["winner"], ("IND", "SA", "tie"))
        for _ in range(600):        # grading runs in the background; the page polls
            code, r = self.post("/api/report", {"id": gid})
            self.assertEqual(code, 200, r)
            if r["ready"]:
                break
            self.assertLessEqual(r["progress"], 1)
            time.sleep(0.2)
        self.assertTrue(r["ready"])
        self.assertGreater(r["n_calls"], 10)
        self.assertEqual(sum(r["counts"].values()), r["n_calls"])
        for c in r["calls"]:
            self.assertIn(c["verdict"], ("good", "costly", "close", "settled", "forced"))

    def play_through(self, s):
        gid = s["id"]
        for _ in range(400):
            if s["result"]:
                return s
            if s["call"]:
                code, s = self.post("/api/pick", {"id": gid, "batter": s["call"]["options"][0]["name"]})
            else:
                code, s = self.post("/api/play", {"id": gid, "until": "call"})
            self.assertEqual(code, 200, s)
        self.fail("match did not finish")

    def test_world_cup_through_the_api(self):
        code, cup = self.post("/api/cup/new", {"seed": 21})
        self.assertEqual(code, 200, cup)
        self.assertEqual(len(cup["fixtures"]), 15)
        played = 0
        for _ in range(6):
            code, r = self.post("/api/cup/next", {"cup": cup["cup"]})
            self.assertEqual(code, 200, r)
            cup = r["cup"]
            if not r["setup"]:
                break
            setup = r["setup"]
            self.assertEqual(setup["cup"]["id"], cup["cup"])
            code, toss = self.post("/api/toss", {"lobby": setup["lobby"], "xi": setup["suggested_xi"], "call": "heads"})
            self.assertEqual(code, 200, toss)
            code, s = self.post("/api/start", {"lobby": setup["lobby"], "choice": "bat"})
            self.assertEqual(code, 200, s)
            s = self.play_through(s)
            self.assertIsNotNone(s["cup"]["result"])          # recorded, super over included
            code, cup = self.post("/api/cup/state", {"cup": cup["cup"]})
            fx = next(f for f in cup["fixtures"] if f["id"] == s["cup"]["fixture"])
            self.assertTrue(fx["result"])
            played += 1
        self.assertTrue(cup["finished"])
        self.assertGreaterEqual(played, 3)
        self.assertEqual(played, {"Super 8": 3, "Semi-final": 4, "Final": 5, "Champions": 5}[cup["stage_reached"]])

    def test_bad_orders_are_400(self):
        lb, s = self.start(seed=2)
        code, err = self.post("/api/orders", {"id": s["id"], "bowling_plan": {"5": "RG Sharma"}})
        self.assertEqual(code, 400)
        code, err = self.post("/api/orders", {"id": s["id"], "order": ["RG Sharma"]})
        self.assertEqual(code, 400)
        code, err = self.post("/api/pick", {"id": s["id"], "batter": "RR Pant"})
        self.assertEqual(code, 400)

    def test_unknown_game(self):
        code, s = self.post("/api/play", {"id": "nope"})
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
