"""Drive whole matches through the HTTP API, as the browser does."""

import json
import threading
import unittest
import urllib.request

from cricket_captain import server


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.serve("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_human_plays_a_full_match(self):
        code, s = self.post("/api/new", {"preset": "1254117", "human": "CSK", "seed": 3})
        self.assertEqual(code, 200)
        self.assertEqual(s["pending"]["kind"], "batting")
        decisions = 0
        while not s["result"]:
            p = s["pending"]
            if p["kind"] == "batting":
                action = {"kind": "decide", "intent": "attack"}
            elif p["kind"] == "bowling":
                ok = [b["name"] for b in p["bowlers"] if b["allowed"]]
                action = {"kind": "decide", "bowler": ok[0], "field": "defensive"}
            else:
                action = {"kind": "decide", "batter": p["batters"][-1]["name"]}
            code, s = self.post("/api/act", {"id": s["id"], "action": action, "since": 10**6})
            self.assertEqual(code, 200, s)
            decisions += 1
        self.assertGreater(decisions, 30)
        self.assertIn(s["winner"], ("CSK", "KKR", "tie"))
        self.assertTrue(0 <= s["winprob"][-1]["p"] <= 1)

    def test_illegal_bowler_is_a_400(self):
        code, s = self.post("/api/new", {"preset": "1254117", "human": "KKR", "seed": 1})
        bowler = next(b["name"] for b in s["pending"]["bowlers"] if b["allowed"])
        code, s = self.post("/api/act", {"id": s["id"], "action": {"kind": "decide", "bowler": bowler}})
        self.assertEqual(code, 200)
        code, s = self.post("/api/act", {"id": s["id"], "action": {"kind": "decide", "bowler": bowler}})
        self.assertEqual(code, 400)
        self.assertIn("bowled the last over", s["error"])

    def test_watch_mode_finishes(self):
        code, s = self.post("/api/new", {"preset": "1370353", "human": "none", "seed": 2})
        self.assertIsNone(s["pending"])
        code, s = self.post("/api/act", {"id": s["id"], "action": {"kind": "over"}})
        self.assertEqual(s["innings"][0]["legal"], 6)
        code, s = self.post("/api/act", {"id": s["id"], "action": {"kind": "finish"}})
        self.assertIsNotNone(s["result"])
        self.assertEqual(s["innings"][1]["overs_limit"], 15)

    def test_unknown_game(self):
        code, s = self.post("/api/act", {"id": "nope", "action": {"kind": "over"}})
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
