"""The model-captain interface, tested without a model."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from cricket_captain import llm_captain as L
from cricket_captain import squads
from cricket_captain import tournament as T


class Parsing(unittest.TestCase):
    def test_extract_json(self):
        self.assertEqual(L.extract_json('{"a": 1}'), {"a": 1})
        self.assertEqual(L.extract_json('My call:\n```json\n{"bowler": "Bumrah"}\n```'), {"bowler": "Bumrah"})
        self.assertEqual(L.extract_json('{"x": "a } b", "y": {"z": 2}} trailing'), {"x": "a } b", "y": {"z": 2}})
        self.assertEqual(L.extract_json('not json {oops} then {"ok": true}'), {"ok": True})
        for bad in ("", None, "no braces", "{unclosed"):
            with self.assertRaises(ValueError):
                L.extract_json(bad)

    def test_names_resolve_and_ambiguity_is_refused(self):
        names = L.Names(squads.INDIA_2024.players)
        for written in ("JJ Bumrah", "Jasprit Bumrah", "bumrah", " Jasprit   BUMRAH "):
            self.assertEqual(names.resolve(written), "JJ Bumrah")
        self.assertEqual(names.resolve("Suryakumar"), "SA Yadav")
        self.assertIsNone(names.resolve("Yadav"))              # Suryakumar or Kuldeep: refused
        self.assertIsNone(names.resolve("Steve Smith"))

    def test_options_are_normalised(self):
        self.assertEqual(L.norm_option("Hit out", L.mx.AGGRESSION), "hit_out")
        self.assertEqual(L.norm_option("WIDE", L.mx.PLANS), "wide")
        self.assertIsNone(L.norm_option("slog", L.mx.AGGRESSION))


class Pipeline(unittest.TestCase):
    def play(self, policy, seed, trace):
        return T.play_cup(seed, captain=lambda: L.ModelCaptain("IND", policy, trace),
                          pick_xi=L.model_pick_xi(policy, trace), choose=L.model_toss(policy, trace), synced=True)

    def test_rules_policy_through_text_reproduces_the_ai_captain(self):
        for seed in (1, 2):
            trace = []
            via_text = self.play(L.RulesPolicy(), seed, trace)
            direct = T.play_cup(seed, synced=True)
            self.assertEqual({k: r["text"] for k, r in via_text.results.items()},
                             {k: r["text"] for k, r in direct.results.items()})
            self.assertTrue(all(r["valid"] for r in trace))
            self.assertEqual({r["kind"] for r in trace} - {"toss"}, {"xi", "bowling", "batting", "new_batter"})

    def test_unusable_replies_fall_back_and_are_counted(self):
        trace = []
        cup = self.play(lambda messages, ctx: "I would bowl Bumrah, he is great.", 4, trace)
        self.assertIsNotNone(cup.champion)
        self.assertTrue(trace)
        self.assertTrue(all(not r["valid"] and r.get("fallback") for r in trace))

    def test_an_ineligible_bowler_is_refused(self):
        def stubborn(messages, ctx):        # always Bumrah, even when he bowled the last over
            if ctx["kind"] == "bowling":
                return '{"bowler": "Jasprit Bumrah", "plan": "mix", "field": "balanced"}'
            return L.RulesPolicy()(messages, ctx)
        trace = []
        self.play(stubborn, 5, trace)
        bowling = [r for r in trace if r["kind"] == "bowling"]
        self.assertTrue(any(r["valid"] for r in bowling))
        refused = [r for r in bowling if not r["valid"]]
        self.assertTrue(refused)
        self.assertIn("not one of the options", refused[0]["error"])

    def test_a_recorded_trace_replays_exactly_and_divergence_is_caught(self):
        import os
        import tempfile
        pol = L.RandomPolicy(3)                  # random answers: a replay must reproduce them exactly
        summary, trace = L.run_cups(pol, cups=1, seed=40)
        self.assertTrue(all("cup_seed" in r and "fixture" in r and "seq" in r for r in trace))
        path = os.path.join(tempfile.mkdtemp(), "trace.jsonl")
        with open(path, "w") as f:
            for r in trace:
                f.write(json.dumps(r) + "\n")
        again, _ = L.replay(path, cups=1, seed=40)
        self.assertEqual(again["cup_results"], summary["cup_results"])
        # change one batting reply: the game must diverge and the replay must say so
        k = next(i for i, r in enumerate(trace) if r["kind"] == "batting" and r.get("valid") and i > 30)
        levels = trace[k]["action"]["aggression"]
        trace[k]["reply"] = json.dumps({"aggression": {b: ("block" if v != "block" else "hit_out")
                                                       for b, v in levels.items()}})
        with open(path, "w") as f:
            for r in trace:
                f.write(json.dumps(r) + "\n")
        with self.assertRaises(L.ReplayMismatch):
            L.replay(path, cups=1, seed=40)

    def test_prompts_carry_the_decision_and_its_options(self):
        trace = []
        self.play(L.RulesPolicy(), 6, trace)
        first = {r["kind"]: r["messages"][1]["content"] for r in reversed(trace)}
        self.assertIn('"bowler"', first["bowling"])
        self.assertIn("wicket chance", first["bowling"])
        self.assertIn("hit_out", first["batting"])
        self.assertIn("plan with a", first["batting"])
        self.assertIn('"xi"', first["xi"])
        self.assertIn("Waiting to bat", first["new_batter"])


class FakeEndpoint(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeEndpoint.seen.append((self.path, body, self.headers.get("Authorization")))
        out = json.dumps({"id": "gen-test", "choices": [{"message": {"content": '{"choice": "bowl"}',
                                                                  "reasoning": "Slow pitch, chase."},
                                                      "finish_reason": "stop"}],
                          "usage": {"prompt_tokens": 100, "completion_tokens": 7}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class Chat(unittest.TestCase):
    def test_chat_policy_speaks_the_openai_format(self):
        httpd = HTTPServer(("127.0.0.1", 0), FakeEndpoint)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            pol = L.ChatPolicy("openai/gpt-oss-20b", base_url=f"http://127.0.0.1:{httpd.server_port}/v1",
                               key_env="CRICKET_TEST_NO_SUCH_KEY", reasoning_effort="low", seed=3)
            reply = pol([{"role": "user", "content": "toss?"}])
            self.assertEqual(L.extract_json(reply), {"choice": "bowl"})
            path, body, auth = FakeEndpoint.seen[-1]
            self.assertEqual(path, "/v1/chat/completions")
            self.assertEqual(body["model"], "openai/gpt-oss-20b")
            self.assertEqual(body["reasoning_effort"], "low")        # vLLM's form; OpenRouter gets {"reasoning": ...}
            self.assertEqual(body["seed"], 3)
            self.assertIsNone(auth)                              # no key in the environment, none sent
            self.assertEqual(pol.usage["prompt_tokens"], 100)
            self.assertEqual(pol.last["reasoning"], "Slow pitch, chase.")      # kept for the decision log
            self.assertEqual(pol.last["id"], "gen-test")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
