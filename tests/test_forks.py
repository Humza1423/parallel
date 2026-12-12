import copy
import unittest

from test_engine import Probe

from engine import DEFAULTS, resolve_fork, run


class ForkTests(unittest.TestCase):
    def setUp(self):
        events = []
        run(DEFAULTS, Probe(), events.append, lambda: False)
        branch = [e for e in events if e.get("branch") == 1]
        self.request = {
            "parent": events[0]["run"],
            "branch": 1,
            "config": events[0]["config"],
            "messages": [e["message"] for e in branch if e["type"] == "message"],
            "receipt": next(e["receipt"] for e in branch if e["type"] == "complete"),
            "turn": 2,
            "scenario": "A fictional picnic.",
            "style": "Use questions.",
        }

    def test_prefix_and_isolation(self):
        original = copy.deepcopy(self.request)
        cfg, fork = resolve_fork(self.request)
        events = []
        model = Probe()
        run(cfg, model, events.append, lambda: False, fork)
        self.assertEqual(self.request, original)
        self.assertNotEqual(events[0]["run"], original["parent"])
        self.assertEqual(events[0]["max_calls"], 14)
        self.assertEqual(events[-1]["state"], "completed")
        self.assertEqual(events[-1]["metrics"]["calls"], 7)
        self.assertEqual(events[1]["message"]["id"], 3)
        self.assertTrue(all(len(batch) == 1 for batch in model.calls))
        first = model.calls[0][0]
        self.assertEqual(first["history"][1:], original["messages"][:2])
        self.assertEqual(first["speaker"], "Jules")
        self.assertEqual(first["scenario"], original["scenario"])
        self.assertEqual(first["style"], original["style"])
        self.assertNotIn("style", model.calls[1][0])
        self.assertEqual(model.calls[1][0]["profile"], DEFAULTS["partner"])
        for event in events:
            self.assertEqual(event.get("branch", 1), 1)
            self.assertNotIn("receipt", event)

    def test_partner_next_and_budget(self):
        cfg, fork = resolve_fork({**self.request, "turn": 7})
        events = []
        model = Probe()
        run(cfg, model, events.append, lambda: False, fork)
        self.assertEqual(events[0]["max_calls"], 4)
        self.assertEqual(events[-1]["metrics"]["calls"], 2)
        self.assertEqual(events[1]["message"]["speaker"], "Maya")
        self.assertNotIn("style", model.calls[0][0])

    def test_reject_tampering(self):
        for changes in (
            {"parent": "0" * 32},
            {"branch": 2},
            {"branch": False},
            {"turn": 8},
            {"turn": -1},
            {"turn": False},
            {"receipt": "0" * 64},
            {"messages": self.request["messages"][:4]},
            {"style": "x" * 151},
            {"scenario": ""},
            {"config": {**DEFAULTS, "turns": 12}},
            {"config": {**DEFAULTS, "partner": "Different"}},
            {"extra": True},
        ):
            with self.assertRaises(ValueError):
                resolve_fork({**self.request, **changes})
        self.request["messages"][0]["text"] = "altered"
        with self.assertRaises(ValueError):
            resolve_fork(self.request)

    def test_cancel_does_not_replace_original(self):
        cfg, fork = resolve_fork({**self.request, "turn": 0})
        events = []
        run(cfg, Probe(), events.append, lambda: len(events) > 1, fork)
        self.assertEqual(events[-1]["state"], "cancelled")
        self.assertEqual(len(self.request["messages"]), 8)
        self.assertEqual(events[-1]["metrics"]["calls"], 1)
