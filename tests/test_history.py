"""Synthetic Instagram export and retrieval fixtures. No user data or downloads."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import history
from history import Memory, merge_messages, parse_archive


def message(sender, stamp, content=None, **extra):
    row = {"sender_name": sender, "timestamp_ms": stamp, **extra}
    if content is not None:
        row["content"] = content
    return row


def dump(rows, **extra):
    return json.dumps(
        {
            "participants": [{"name": "Alex"}, {"name": "Lee"}],
            "title": "Library",
            "messages": rows,
            **extra,
        }
    ).encode()


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, value in files:
            archive.writestr(path, value)
    return buf.getvalue()


def utterances(*turns):
    return [
        {"id": str(i), "speaker": s, "timestamp": t, "text": text}
        for i, (s, t, text) in enumerate(turns)
    ]


def fictional():
    return utterances(
        ("partner", 0, "Want to meet for lunch?"),
        ("self", 30_000, "i prefer noodles"),
        ("self", 40_000, "want dumplings too? 🥟"),
        ("partner", 90_000, "I'll bring soup"),
        ("partner", 86_400_000, "did you pack the umbrella?"),
        ("self", 86_460_000, "yes"),
        ("self", 86_463_000, "rain rain go away"),
        ("self", 174_000_000, "hello again"),
    )


class ArchiveTests(unittest.TestCase):
    def test_pages_sorted_unicode_multiplicity_and_stable_reimport(self):
        duplicate = message("Lee", 1000, "ok")
        a = dump(
            [message("Alex", 1200, "Café 中文 ð\x9f\x8c\x8d"), duplicate, duplicate],
            thread_path="inbox/library_1",
        )
        b = dump(
            [message("Lee", 500, "one"), message("Alex", 200, "MÃ¼ller â€™")],
            thread_path="inbox/library_1",
        )
        paths = [
            ("messages/inbox/library_1/message_1.json", a),
            ("messages/inbox/library_1/message_2.json", b),
            ("profile.json", b"not selected"),
        ]
        (thread,) = parse_archive(zipped(paths))
        self.assertEqual(thread, parse_archive(zipped(reversed(paths)))[0])
        rows = thread["messages"]
        self.assertEqual(
            [m["text"] for m in rows], ["Müller ’", "one", "ok", "ok", "Café 中文 🌍"]
        )
        self.assertEqual(len({m["id"] for m in rows}), 5)
        self.assertEqual(thread["key"], parse_archive(a)[0]["key"])
        self.assertEqual(merge_messages(rows, parse_archive(a)[0]["messages"]), rows)
        self.assertEqual(merge_messages(rows, rows), rows)
        self.assertEqual(len(merge_messages(rows[1:], rows[1:])), 4)

    def test_media_reactions_reply_ids_and_metadata_minimization(self):
        original = dump(
            [
                message(
                    "Lee",
                    20,
                    photos=[{"uri": "path-do-not-retain"}],
                    reply_to_message={"message_id": "m1"},
                ),
                message(
                    "Alex",
                    10,
                    "hello",
                    message_id="m1",
                    reactions=[
                        {"actor": "Lee", "reaction": "🥲", "junk": "never-keep"}
                    ],
                ),
                message("Lee", 30, "removed", is_unsent=True),
                message(
                    "Lee",
                    40,
                    reply_to_message_id="not-in-this-file",
                    audio_files=[{"uri": "irrelevant"}],
                ),
            ]
        )
        rows = parse_archive(original)[0]["messages"]
        self.assertEqual(rows[1]["replyTo"], rows[0]["id"])
        self.assertEqual(rows[1]["attachmentType"], "photo")
        self.assertEqual(rows[0]["reactions"], [{"actor": "Lee", "reaction": "🥲"}])
        self.assertEqual(rows[2]["text"], "[Unavailable]")
        self.assertEqual(rows[3]["attachmentType"], "audio")
        self.assertNotIn("replyTo", rows[3])
        self.assertNotRegex(
            json.dumps(rows), "path-do-not-retain|never-keep|irrelevant|removed"
        )

    def test_thread_ids_and_metadata_updates(self):
        def page(path, title, reactions):
            return dump(
                [message("Alex", 5, "yes", reactions=reactions)],
                thread_path=path,
                title=title,
            )

        original = page("inbox/one", "Library", [])
        updated = page("inbox/one", "New title", [{"actor": "Lee", "reaction": "❤️"}])
        other = page("inbox/two", "Library", [])
        one, two = parse_archive(
            zipped([("one/message_1.json", original), ("two/message_1.json", other)])
        )
        self.assertNotEqual(one["key"], two["key"])
        self.assertNotEqual(one["messages"][0]["id"], two["messages"][0]["id"])
        later = parse_archive(updated)[0]
        self.assertEqual(one["key"], later["key"])
        self.assertEqual(
            merge_messages(one["messages"], later["messages"]), later["messages"]
        )

    def test_malformed_archive_limits_and_bad_fields(self):
        good = dump([message("Alex", 0, "a")])
        for bad in [
            b"",
            b"PKbad",
            b"{}",
            "[]",
            b"\xff",
            b'{"messages":[],"messages":[]}',
            dump([message("a", -1)]),
            dump([message("a", True)]),
            dump([message("x", 1, "\ud800")]),
            dump([message("a", 1, "a" * (history.MAX_TEXT + 1))]),
            zipped([("../a/message_1.json", good)]),
            zipped([("/message_1.json", good)]),
            zipped([("a\\message_1.json", good)]),
            zipped([("notes.txt", good)]),
            zipped([("message_1.json", b" " * 2**21)]),
            zipped([("a/message_1.json", good), ("b/message_1.json", good)]),
        ]:
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                parse_archive(bad)
        with patch.object(history, "MAX_ARCHIVE", 1), self.assertRaises(ValueError):
            parse_archive(good)
        with patch.object(history, "MAX_EXPANDED", 1), self.assertRaises(ValueError):
            parse_archive(zipped([("message_1.json", good)]))
        with patch.object(history, "MAX_MESSAGES", 1), self.assertRaises(ValueError):
            parse_archive(dump([message("Lee", 10), message("Lee", 5)]))


class MemoryTests(unittest.TestCase):
    def test_evidence_time_voice_and_explicit_self_report(self):
        rows = fictional()
        memory = Memory(rows, semantic=False)
        profile = memory.profile("self")
        stats = profile["stats"]
        self.assertEqual(stats["messages"], 5)
        self.assertEqual(stats["bursts"], 3)
        self.assertEqual(stats["sessions"], 3)
        self.assertEqual(stats["medianReplyMinutes"], 0.75)
        self.assertEqual(stats["questionRate"], 0.2)
        self.assertEqual(stats["emojiRate"], 0.2)
        self.assertEqual(stats["lowercaseRate"], 1)
        self.assertIn("rain", stats["topWords"])
        self.assertIn("UTC", json.dumps(profile))
        self.assertTrue(
            any(
                "noodles" in obs["text"] and "1" in obs["ids"]
                for obs in profile["observations"]
            )
        )
        self.assertTrue(
            any(
                "After a question" in obs["text"] and "0" in obs["ids"]
                for obs in profile["observations"]
            )
        )
        self.assertTrue(
            all(
                o["ids"] and set(o["ids"]) <= {m["id"] for m in rows}
                for o in profile["observations"]
            )
        )
        profile["stats"]["messages"] = -1
        self.assertEqual(memory.profile("self")["stats"]["messages"], 5)

    def test_causal_prefix_snapshot_excludes_future_even_if_unsorted(self):
        rows = fictional()
        future = rows[4]["timestamp"]
        rows[0]["reactions"] = [{"actor": "future-only", "timestamp": future + 1}]
        memory = Memory(reversed(rows), cutoff=future, semantic=False)
        rows[1]["text"] = "changed after construction"
        result = memory.retrieve("self", "lunch")
        self.assertEqual(
            result,
            [
                {
                    "context": "Want to meet for lunch?",
                    "response": "i prefer noodles\nwant dumplings too? 🥟",
                    "ids": ["0", "1", "2"],
                }
            ],
        )
        self.assertEqual(memory.profile("partner")["stats"]["reactions"], 0)
        self.assertEqual(memory.retrieve("self", "umbrella"), [])
        self.assertNotRegex(
            json.dumps([result, memory.profile("self")]),
            "future-only|rain|changed after",
        )

    def test_query_matches_only_incoming_turn_without_cross_session_bleed(self):
        m = Memory(fictional(), semantic=False)
        self.assertEqual(m.retrieve("self", "noodles"), [])
        self.assertEqual(m.retrieve("partner", "soup"), [])
        self.assertEqual(m.retrieve("partner", "noodles")[0]["ids"], ["1", "2", "3"])
        self.assertEqual(m.retrieve("self", "soup"), [])
        self.assertEqual(m.retrieve("self", "umbrella")[0]["ids"], ["4", "5", "6"])
        self.assertEqual(m.retrieve("self", "", limit=3), [])
        self.assertEqual(m.retrieve("partner", "lunch", limit=0), [])
        with self.assertRaises(ValueError):
            m.retrieve("self", "q", -1)

    def test_explicit_reply_and_strict_gap_boundary(self):
        rows = utterances(
            ("partner", 0, "first topic"),
            ("self", 10, "ok"),
            ("partner", 20, "second topic"),
            ("self", 30, "going back"),
            ("partner", 30 + history._GAP, "new session"),
        )
        rows[3]["replyTo"] = "0"
        m = Memory(rows, semantic=False)
        self.assertEqual(m.retrieve("self", "first", 1)[0]["ids"], ["0", "3"])
        self.assertEqual(m.retrieve("partner", "going back"), [])
        self.assertEqual(m.profile("self")["stats"]["sessions"], 2)

    def test_no_model_explicit_lexical_fallback_and_empty_history(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(history, "MODEL_DIR", Path(folder)),
        ):
            memory = Memory(fictional())
            self.assertEqual(memory.mode, "lexical")
            self.assertIsNone(memory.model)
            self.assertEqual(memory.profile("self")["stats"]["mode"], "lexical")
            self.assertEqual(
                memory.retrieve("self", "umbrella")[0]["ids"], ["4", "5", "6"]
            )
        self.assertEqual(
            Memory([], semantic=False).profile("partner")["observations"], []
        )
        with self.assertRaises(ValueError):
            Memory(fictional() * 2, semantic=False)

    @unittest.skipUnless(
        (history.MODEL_DIR / "model.onnx").exists(),
        "Run setup-embeddings.sh to test real multilingual E5",
    )
    def test_real_onnx_context_semantics_and_memory_isolation(self):
        rows = utterances(
            ("partner", 0, "Should we bring an umbrella today?"),
            ("self", 1, "sure"),
            ("partner", 2, "Would you like to eat pizza for lunch?"),
            ("self", 3, "yes"),
            ("partner", 4, "Have you packed your suitcase for vacation?"),
            ("self", 5, "tomorrow"),
        )
        memory = Memory(rows)
        self.assertEqual(memory.mode, "semantic+lexical")
        self.assertEqual(
            memory.retrieve("self", "Will it rain this afternoon?", 1)[0]["ids"],
            ["0", "1"],
        )
        self.assertEqual(
            memory.retrieve("self", "Tu veux une pizza pour le déjeuner ?", 1)[0][
                "ids"
            ],
            ["2", "3"],
        )
        self.assertEqual(
            memory.retrieve("self", "packing bags and luggage", 1)[0]["ids"], ["4", "5"]
        )
        clean = Memory(rows, cutoff=2)
        self.assertFalse(clean._vectors)
        self.assertTrue(
            all(
                set(hit["ids"]) <= {"0", "1"}
                for hit in clean.retrieve("self", "packing bags")
            )
        )
        self.assertEqual(
            Memory(rows, semantic=False).retrieve("self", "packing bags and luggage"),
            [],
        )


if __name__ == "__main__":
    unittest.main()
