"""Held-out likelihood invariants. No downloaded model required."""

import json
import math
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import scoring


def tokenizer(n=2):
    return SimpleNamespace(
        apply_chat_template=lambda messages, **_: [11, 12, 13],
        encode=lambda reply, **_: [90] * n,
        eos_token_id=99,
    )


def test_response_budget_does_not_truncate_context_or_invent_stop():
    prefix, target, complete = scoring.encode(tokenizer(), [], "short")
    assert target == [90, 90, 99] and complete
    for n in (128, 1800):
        context, target, full = scoring.encode(tokenizer(n), [], "long")
        assert prefix == context and target == [90] * 128 and not full
    with pytest.raises(ValueError):
        scoring.encode(tokenizer(0), [], "")


def test_mask_matches_exact_conditional_probability():
    mx = pytest.importorskip("mlx.core")

    class Hidden:
        embed_tokens = SimpleNamespace(as_linear=lambda h: h)

        def __call__(self, x):
            # Only prefix and previously observed targets enter the causal model.
            assert x.tolist() == [[1, 0, 1, 0]]
            return mx.array(
                [[[0.0, 100.0], [0.0, 100.0], [0.0, 0.0], [0.0, math.log(3)]]]
            )

    bits = scoring.surprisal(SimpleNamespace(model=Hidden()), [1, 0, 1], [0, 1])
    assert bits == pytest.approx(-math.log2(0.5 * 0.75), abs=1e-6)


def test_matched_weighting_without_private_text():
    results = scoring.Accumulator()
    with patch("scoring.surprisal", side_effect=[4, 12, 2, 16]):
        for name in ("base", "retrieval"):
            for n in (1, 3):
                results.record(name, None, tokenizer(n), [], "private reply")
    modes = {k: {"situations": 2, "samples": 10} for k in ("base", "retrieval")}
    results.attach(modes)
    assert modes["base"]["bits_per_token"] == pytest.approx(16 / 6)
    assert modes["retrieval"]["delta_bits"] == pytest.approx(2 / 6)
    assert modes["retrieval"]["better_than_base"] == 1
    assert modes["retrieval"]["delta_interval95"] is None
    assert modes["retrieval"]["scored_tokens"] == 6
    assert "private reply" not in json.dumps(modes)
    modes["retrieval"]["situations"] = 4
    with pytest.raises(ValueError):
        results.attach(modes)


def test_bootstrap_resamples_situations():
    assert scoring.paired_interval([-2] * 8, [4] * 8) == [-0.5, -0.5]
    low, high = scoring.paired_interval([-2, 2] * 8, [4] * 16)
    assert low < 0 < high
