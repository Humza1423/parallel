import json
import unittest
from unittest.mock import patch

from engine import (
    DEFAULTS,
    DIMENSIONS,
    PEOPLE,
    anchors,
    parse,
    preset,
    run,
    scrub,
    validate,
)


class Probe:
    def __init__(self, bad=False):
        self.calls = []
        self.bad = bad

    def stream(self, requests, judge, check):
        items = [json.loads(req[1]["content"]) for req in requests]
        self.calls.append(items)
        for i, item in enumerate(items):
            check()
            reply = {"text": f"branch-{i}", "end": False}
            if judge:
                reply = {k: "Note" for k in item["focus"]}
            if self.bad and item.get("style") == DEFAULTS["styles"][1]:
                reply = {}
            yield i, json.dumps(reply), 10, 2


class EngineTests(unittest.TestCase):
    def execute(self, model=None):
        events = []
        run(DEFAULTS, model or Probe(), events.append, lambda: False)
        return events

    def test_personalities_reach_the_model(self):
        for name in PEOPLE:
            cfg = preset(name)
            model = Probe()
            events = []
            run(cfg, model, events.append, lambda: False)
            for i in range(3):
                first = model.calls[0][i]
                self.assertEqual(first["history"][0]["speaker"], name)
                self.assertEqual(first["history"][0]["text"], cfg["opening"])
                self.assertEqual(first["style"], cfg["styles"][i])
                reply = model.calls[1][i]
                self.assertEqual(reply["profile"], cfg["partner"])
                self.assertEqual(reply["speaker"], name)
            self.assertEqual(events[-1]["state"], "completed")

    def test_unknown_person(self):
        for wrong in ["someone else", None, ["Maya"]]:
            with self.assertRaises(ValueError):
                validate({**DEFAULTS, "name": wrong})

    def test_isolation(self):
        model = Probe()
        events = self.execute(model)
        self.assertEqual(events[-1]["state"], "completed")
        self.assertEqual(events[-1]["metrics"]["calls"], 27)
        for turn, items in enumerate(model.calls):
            self.assertEqual(len(items), 3)
            for branch, item in enumerate(items):
                if turn == 8:
                    self.assertEqual(set(item), {"scenario", "history", "focus"})
                elif turn % 2:
                    self.assertNotIn("style", item)
                    self.assertEqual(item["profile"], DEFAULTS["partner"])
                else:
                    self.assertEqual(item["style"], DEFAULTS["styles"][branch])
                self.assertEqual(len(item["history"]), turn + 1)
                for n, msg in enumerate(item["history"][1:]):
                    self.assertEqual(msg["text"], f"branch-{branch}")
                    self.assertEqual(msg["speaker"], "Maya" if n % 2 else "Jules")

    def test_partial_and_retry_limit(self):
        events = self.execute(Probe(True))
        self.assertEqual(events[-1]["state"], "partial")
        self.assertEqual(events[-1]["metrics"]["errors"], 2)
        self.assertEqual([e["branch"] for e in events if e["type"] == "failure"], [1])
        self.assertEqual(len([e for e in events if e["type"] == "evaluation"]), 2)

    def test_cancel(self):
        events = []
        run(DEFAULTS, Probe(), events.append, lambda: len(events) > 1)
        self.assertEqual(events[-1]["state"], "cancelled")
        self.assertEqual(len(events), 3)

    def test_timeout(self):
        with patch("engine.time.monotonic", side_effect=[0, 0, 181, 181]):
            self.assertEqual(self.execute()[-1]["state"], "timeout")

    def test_focus_anchors(self):
        history = [
            {"id": n, "text": "I prefer coffee" if n == 4 else "Okay"} for n in range(9)
        ]
        self.assertEqual([m["id"] for m in anchors(history).values()], [1, 3, 4, 8, 7])
        with self.assertRaises(ValueError):
            parse(
                json.dumps({k: [1, "Repeated first reply"] for k in DIMENSIONS}),
                history,
                True,
            )
        self.assertEqual({m["id"] for m in anchors(history[:2]).values()}, {1})

    def test_server_owns_evidence(self):
        raw = json.dumps({k: "Note" for k in DIMENSIONS})
        h = [{"id": 0, "text": "Hi"}, {"id": 1, "text": "Okay"}]
        valid = parse(raw, h, True)
        self.assertEqual(valid["Tone"], [1, "Note"])
        h[-1]["id"] = 9
        with self.assertRaises(ValueError):
            parse(raw, h, True)
        with self.assertRaises(ValueError):
            parse(
                json.dumps({k: "80% chance" for k in DIMENSIONS}),
                [{}, {"id": 1, "text": "Hi"}],
                True,
            )

    def test_reject_verbatim_echo_but_allow_short_goodbye(self):
        text = "I will see you at the library"
        with self.assertRaises(ValueError):
            parse(
                json.dumps({"text": text.upper(), "end": False}),
                [{"text": text}],
                False,
            )
        self.assertTrue(
            parse('{"text":"Goodbye!","end":true}', [{"text": "Goodbye!"}], False)[
                "end"
            ]
        )

    def test_retry_has_a_strict_single_line_contract(self):
        self.assertEqual(
            parse("SAY: Hello!", [], False, True), {"text": "Hello!", "end": False}
        )
        self.assertTrue(parse("END: Goodbye.", [], False, True)["end"])
        for line in ("no label", "SAY:", "SAY: one\nSAY: two", "SAY: {}"):
            with self.assertRaises(ValueError):
                parse(line, [], False, True)
        with self.assertRaises(ValueError):
            parse("SAY: No alternate format on the first attempt", [], False)

    def test_retry_allows_only_well_formed_alternate_json(self):
        self.assertTrue(parse('{"text":"See you!","end":true}', [], False, True)["end"])
        for reply in ("{}", '{"end":true}', '{"text":"x","end":1}'):
            with self.assertRaises(ValueError):
                parse(reply, [], False, True)

    def test_invalid_evidence(self):
        for mid, note in ((True, "ok"), (3, "ok"), (1, "80% chance")):
            with self.assertRaises(ValueError):
                parse(
                    json.dumps({k: [mid, note] for k in DIMENSIONS}),
                    [{}, {"id": 1, "text": "ok"}],
                    True,
                )
        with self.assertRaises(ValueError):
            parse('{"text":"x","end": 0}', [], False)

    def test_bounds_and_redaction(self):
        for fields in (
            {"transcript": "Me: Fictional sample"},
            {"calibration": {"count": 3}},
            {"turns": 13},
            {"styles": ["one"]},
            {"user": " "},
            {"partner": "*" * 241},
        ):
            with self.assertRaises(ValueError):
                validate({**DEFAULTS, **fields})
        self.assertEqual(
            scrub("a@test.net @alex +1 222 333 4444"), "[removed] [removed] [removed]"
        )
