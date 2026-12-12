"""Deterministic tests of the data boundary, objective, benchmark, and blind gate."""

import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import benchmark
import training


def messages(n=100):
    rows = []
    for i in range(n):
        for j, (speaker, text) in enumerate(
            (("partner", f"topic {i}"), ("self", f"private answer {i}"))
        ):
            rows.append(
                {
                    "id": str(2 * i + j),
                    "timestamp": i * 86400000 + j * 2000,
                    "speaker": speaker,
                    "text": text,
                }
            )
    return rows


class TrainingBoundary(unittest.TestCase):
    def test_split_and_response_bubbles(self):
        rows = messages()
        rows.insert(
            2,
            {
                "speaker": "self",
                "timestamp": 4000,
                "text": "and one more",
                "id": "extra",
            },
        )
        data = training.split(rows[::-1], "self")
        self.assertEqual(
            [len(part) for part in (data.train, data.validation, data.test)],
            [70, 15, 15],
        )
        self.assertEqual(data.train[0].response, "private answer 0\nand one more")
        self.assertEqual(data.context(data.train[0]), [rows[0]])
        self.assertEqual(data.messages[data.training_end], rows[141])
        self.assertEqual(data.test[0].response, "private answer 85")
        self.assertEqual(data.digest, training.split(rows, "self").digest)

    def test_cannot_split_within_session(self):
        rows = messages(102)
        for i, m in enumerate(rows):
            m["timestamp"] = i
        with self.assertRaisesRegex(ValueError, "sessions"):
            training.split(rows, "self")
        for i, m in enumerate(rows):
            m["timestamp"] += training.GAP * (i // 4)
        data = training.split(rows, "self")
        self.assertEqual(len(data.train), 70)
        self.assertEqual(data.train[0].start, data.train[1].start)
        self.assertFalse(
            {c.start for c in data.train} & {c.start for c in data.validation}
        )
        self.assertFalse(
            {c.start for c in data.validation} & {c.start for c in data.test}
        )
        self.assertEqual(len(benchmark.situations(data, 64)), len(data.test) // 2)

    def test_eligibility_before_model_load(self):
        with patch("training.load_base") as load:
            for rows in (messages(99), messages() + [messages()[0]], messages(1) * 200):
                with self.assertRaises(ValueError):
                    training.train(rows, "self", lambda p: None, lambda: None)
            load.assert_not_called()

    def test_cancel_before_model_load(self):
        def cancel():
            raise InterruptedError

        with patch("training.load_base") as load:
            with self.assertRaises(InterruptedError):
                training.train(messages(), "self", lambda p: None, cancel)
            with self.assertRaises(InterruptedError):
                benchmark.evaluate(messages(), "self", check=cancel)
            load.assert_not_called()

    def test_token_window_and_assistant_stop(self):
        tok = SimpleNamespace(
            apply_chat_template=lambda *a, **kw: list(range(3000)),
            encode=lambda text, **kw: [8000, 8001],
            eos_token_id=9000,
        )
        seq, offset = training.tokenize(tok, [], "private")
        self.assertEqual((len(seq), offset), (2048, 2045))
        self.assertEqual(seq[offset - 1 :], [2999, 8000, 8001, 9000])
        tok.encode = lambda *a, **kw: [2] * 2048
        with self.assertRaises(ValueError):
            training.tokenize(tok, [], "oversized")

    def test_loss_predicts_only_response(self):
        try:
            import mlx.core as mx
            import mlx.nn as nn
        except ImportError:
            self.skipTest("MLX is needed for the exact objective check")

        # Per-position logits independent of inputs. Prefix logits cannot affect loss.
        class Hidden:
            embed_tokens = SimpleNamespace(as_linear=lambda h: h)

            def __call__(self, x):
                return mx.array([[[50.0, 0.0], [0.0, 50.0], [1.0, 2.0], [4.0, 0.0]]])

        seq = mx.array([[0, 1, 0, 1, 0]])
        model = SimpleNamespace(model=Hidden())
        value = training._loss(model, seq, 3).item()
        reference = nn.losses.cross_entropy(
            mx.array([[1.0, 2.0], [4.0, 0.0]]), mx.array([1, 0]), reduction="mean"
        )
        self.assertAlmostEqual(value, reference.item(), places=6)

    def test_adapter_integrity_before_model_mutation(self):
        with patch("training._attach") as attach:
            with self.assertRaises(ValueError):
                training.apply(
                    None,
                    b"invalid",
                    {
                        "format": training.FORMAT,
                        "config": training.CONFIG,
                        "sha256": "bad",
                    },
                )
            attach.assert_not_called()


def review(n=8, repeats=5, copying=False):
    data = training.split(messages(), "self")
    cases = benchmark.situations(data, n)
    outputs = {
        "retrieval": [["a different idea"] * repeats for _ in cases],
        "adapter": [["adapter reply"] * repeats for _ in cases],
    }
    if copying:
        data.messages[0]["text"] = "I remember this whole line about a walk by the lake"
        outputs["adapter"][0][0] = data.messages[0]["text"]
    return benchmark.summarize(data, cases, outputs, repeats, "test-adapter")


class BlindReview(unittest.TestCase):
    def test_one_vote_per_situation_and_private_restore(self):
        session = review()
        self.assertEqual(session.report()["total"], 8)
        self.assertEqual(session.report()["modes"]["adapter"]["samples"], 40)
        pair = session.next_pair()
        self.assertEqual(set(pair), {"id", "a", "b", "context"})
        self.assertNotIn("private answer", json.dumps(pair))
        session.judge(pair["id"], "tie")
        self.assertIsNone(session.report()["wins"])
        with self.assertRaises(ValueError):
            session.judge(pair["id"], "a")
        private = json.loads(json.dumps(session.to_dict()))
        resumed = benchmark.restore(private)
        self.assertEqual(session.report(), resumed.report())
        self.assertEqual(session.next_pair(), resumed.next_pair())
        self.assertNotIn("topic", json.dumps(session.report()))
        private["key"].clear()
        with self.assertRaises(ValueError):
            benchmark.restore(private)

    def test_gate_and_wilson_bound(self):
        self.assertLess(benchmark.lower95(6, 8), 0.5)
        self.assertGreater(benchmark.lower95(7, 8), 0.5)
        for size, wins, copying, expected in [
            (8, 6, False, False),
            (8, 7, False, True),
            (7, 7, False, False),
            (8, 8, True, False),
        ]:
            session = review(size, copying=copying)
            key = session.to_dict()["key"]
            for i, pair in enumerate(session.pairs):
                self.assertFalse(session.promote())
                session.judge(pair["id"], key[pair["id"]] if i < wins else "tie")
            self.assertEqual(session.promote(), expected)
            self.assertIsNone(session.next_pair())

    def test_exact_duplicates_cannot_win(self):
        session = review()
        for pair in session.pairs:
            pair["a"] = pair["b"]
            session.judge(pair["id"], "a")
        self.assertEqual(session.report()["ties"], 8)
        self.assertFalse(session.promote())

    def test_deduplicate_context_and_check_copy_metric(self):
        rows = messages()
        for m in rows:
            if m["speaker"] == "partner":
                m["text"] = "Always the same"
        self.assertEqual(len(benchmark.situations(training.split(rows, "self"), 8)), 1)
        index = benchmark.copy_index(
            [{"text": "One two three four five six seven eight nine."}]
        )
        stats = benchmark.measure(
            "two three four five six seven eight nine", "something", index
        )
        self.assertEqual(stats["copy_rate"], 1)
        self.assertEqual(stats["token_f1"], 0)
        self.assertGreater(
            benchmark.measure("ok ok ok ok", "ok", index)["repeated_trigrams"], 0
        )

    def test_four_modes_training_prefix_and_no_reference_leak(self):
        rows = messages()
        meta = {
            "speaker": "self",
            "source_sha256": training.split(rows, "self").digest,
            "sha256": "sample",
        }
        calls = []
        generated = []

        def build(context, memory, speaker, branch, mode):
            calls.append((context, mode))
            return [{"role": "user", "content": context[-1]["text"]}]

        def generate(model, tok, requests, check):
            generated.append(requests)
            yield 0, "simulated", 1, 1

        with (
            patch("history.Memory") as memory,
            patch("scoring.Accumulator"),
            patch("training.load_base", return_value=(object(), object())),
            patch("training.apply") as apply,
            patch("simulation.build_prompt", side_effect=build),
            patch("simulation.generate", side_effect=generate),
        ):
            memory.return_value.mode = "lexical"
            sess = benchmark.evaluate(rows, "self", (b"data", meta), limit=2, repeats=3)
            self.assertEqual(memory.call_args.args[0], rows[:140])
            self.assertEqual(len(generated), 24)
            self.assertFalse(any("private answer" in str(ctx) for ctx, _ in calls))
            self.assertEqual(
                [m for _, m in calls],
                ["base"] * 2 + ["profile"] * 2 + ["retrieval"] * 4,
            )
            self.assertEqual(sess.report()["total"], 2)
            self.assertNotIn("simulated", json.dumps(sess.report()))
            apply.assert_called_once()
            with self.assertRaises(ValueError):
                benchmark.evaluate(messages(101), "self", (b"data", meta))

    def test_cli_defaults_to_no_training_or_text_output(self):
        out = io.StringIO()
        with (
            patch("sys.argv", ["benchmark.py", "--speaker", "self"]),
            patch("sys.stdin", io.StringIO(json.dumps(messages()))),
            patch("training.train") as train,
            patch("benchmark.evaluate", return_value=review()),
            redirect_stdout(out),
        ):
            benchmark.main()
        train.assert_not_called()
        self.assertNotIn("topic", out.getvalue())
        self.assertFalse(json.loads(out.getvalue())["promote"])
