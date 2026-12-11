import json
import unittest

from cricket_captain import selfplay_data as sp


def _decision(user, reply, kind="bowling", valid=True):
    return {"kind": kind, "valid": valid, "reply": reply,
            "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": user}]}


class CanonicalReplyTest(unittest.TestCase):
    def test_plain_and_fenced_json(self):
        self.assertEqual(sp.canonical_reply('{"bowler": "A"}'), json.dumps({"bowler": "A"}))
        self.assertEqual(sp.canonical_reply('Here is my call.\n```json\n{"bowler": "A"}\n```'),
                         json.dumps({"bowler": "A"}))

    def test_no_object(self):
        self.assertIsNone(sp.canonical_reply("I would bowl Bumrah"))
        self.assertIsNone(sp.canonical_reply("[1, 2]"))


class SelectTest(unittest.TestCase):
    def setUp(self):
        shared = _decision("over 1", '{"bowler": "A"}')          # every play made this call
        self.groups = {
            (7000, "s8-1"): {
                0: (1, [shared, _decision("over 2, play 0", '{"bowler": "B"}')]),
                1: (0, [shared, _decision("over 2, play 1", '{"bowler": "C"}')]),
            },
            (7000, "s8-2"): {0: (1, [_decision("x", '{"a": 1}')]), 1: (1, [_decision("y", '{"a": 2}')])},
            (7000, "final"): {0: (1, [_decision("z", '{"a": 3}')])},
        }

    def test_shared_calls_cancel_and_winners_are_kept(self):
        rows, stats = sp.select(self.groups, exclude=set())
        kept = [r["prompt"][1]["content"] for r in rows]
        self.assertEqual(kept, ["over 2, play 0"])                # the winning play's own call only
        self.assertEqual(rows[0]["prompt"][-1], {"role": "assistant", "content": json.dumps({"bowler": "B"})})
        self.assertEqual((stats["groups_split"], stats["groups_all_won"], stats["groups_single_play"]), (1, 1, 1))

    def test_threshold_and_eval_exclusion(self):
        self.assertEqual(sp.select(self.groups, exclude=set(), min_score=0.5)[0], [])   # credit is exactly 0.5
        rows, stats = sp.select(self.groups, exclude={"over 2, play 0"})
        self.assertEqual((rows, stats["dropped_eval_prompt"]), ([], 1))

    def test_invalid_replies_are_skipped(self):
        self.groups[(7000, "s8-1")][0] = (1, [_decision("over 2, play 0", '{"bowler": "B"}', valid=False)])
        self.assertEqual(sp.select(self.groups, exclude=set())[0], [])


if __name__ == "__main__":
    unittest.main()
