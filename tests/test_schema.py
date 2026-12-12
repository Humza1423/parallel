import json
import unittest

from engine import DEFAULTS, DIMENSIONS, check_reply, preset, prompt
from local_model import LocalModel
from schema import Frame, delimiters


def emit_string(frame, token):
    out = [frame.emit(token)]
    while frame.pending:
        out.append(frame.pending.popleft())
    return bytes(out).decode()


class FrameTests(unittest.TestCase):
    def test_row_limits_are_derived_from_only_the_current_conversation(self):
        model = LocalModel.__new__(LocalModel)
        model.index_tokens(
            {"ĠSaturday": 1, "ĠSunday": 2, "Ġbook": 3, ".": 4, "2": 5, '?"': 6}
        )
        history = [{"text": DEFAULTS["opening"]}]
        closing, blocked = model.constraints(prompt(DEFAULTS, 1, history, False))
        self.assertEqual(set(blocked), {2, 3, 5})
        self.assertEqual(closing[4], ".")
        self.assertEqual(closing[6], "?")
        history.append({"text": "Do you like that book?"})
        closing, blocked = model.constraints(prompt(DEFAULTS, 1, history, False))
        self.assertEqual(set(blocked), {2, 5})
        self.assertNotIn(4, closing)
        closing, blocked = model.constraints(prompt(DEFAULTS, 0, history[:1], False))
        self.assertNotIn(4, closing)
        self.assertIn(3, blocked)

    def test_folded_punctuation_and_boolean(self):
        closing = delimiters({'?"}Ċ': 300, "hello": 301, '."': 302})
        self.assertEqual(closing, {300: "?", 302: "."})
        for end in ("true", "false"):
            row = Frame(False, str.encode, closing)
            raw = '{"text":"Coffee' + emit_string(row, 300)
            self.assertEqual(row.mode, "decision")
            raw += end[:-1] + emit_string(row, ord(end[-1]))
            self.assertEqual(row.mode, "done")
            self.assertEqual(json.loads(raw), {"text": "Coffee?", "end": end == "true"})

    def test_review_slots_do_not_share_state(self):
        row, second = (Frame(True, str.encode, {300: "."}) for _ in range(2))
        raw = '{"Clarity":"'
        for index in range(5):
            raw += f"Note {index}" + emit_string(row, 300)
        self.assertEqual(
            json.loads(raw), {key: f"Note {i}." for i, key in enumerate(DIMENSIONS)}
        )
        self.assertEqual(row.mode, "done")
        self.assertEqual(len(second.fields), 4)
        self.assertEqual(second.mode, "text")

    def test_dates_and_identity(self):
        source = [{"text": DEFAULTS["opening"]}]
        check_reply("Saturday works.", DEFAULTS, 1, source)
        for text in (
            "Tuesday at noon",
            "Coffee, 午后的阳光, okay?",
            "I'll bring the book we talked about.",
            "Thanks for the book you mentioned.",
            "A broken character �",
            "See you at 8pm",
            "Around three?",
            "My dog will love you",
            "Nina, yes.",
            "Sure. END: Bye.",
            "Tomorrow.",
            "Next week?",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                check_reply(text, DEFAULTS, 0, source)
        check_reply(
            "Tuesday then.", {**DEFAULTS, "opening": "How about Tuesday?"}, 0, source
        )
        check_reply("Thanks Nina!", preset("Nina"), 0, source)

    def test_reserved_only_applies_to_the_unedited_jules_style(self):
        query = "Want a long walk and coffee at the park together?"
        for line in (query, "Really?", "I can go for a long walk in the forest."):
            with self.assertRaises(ValueError):
                check_reply(line, DEFAULTS, 1, [{}])
        check_reply(query, DEFAULTS, 1, [{}, {}])
        changed = preset("Maya")
        changed["styles"][1] = "Ask questions"
        check_reply(query, changed, 1, [{}])
        self.assertNotEqual(changed["styles"][1], DEFAULTS["styles"][1])
