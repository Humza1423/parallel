"""Paired held-out response log loss. Only aggregates leave this module."""

import math
import random
from collections import defaultdict
from statistics import quantiles

# Match simulation.generate's maximum completion. Never shorten a prompt based
# on the reference length. A long target contributes its actual first 128 ids.
WINDOW = 128


def encode(tokenizer, prompt, answer):
    context = list(
        tokenizer.apply_chat_template(
            prompt, add_generation_prompt=True, tokenize=True, enable_thinking=False
        )
    )
    target = list(
        tokenizer.encode(answer.replace("<|", "‹|"), add_special_tokens=False)
    )
    if not context or not target or len(context) > 8192:
        raise ValueError("Cannot score an empty reply or invalid chat prefix")
    full = len(target) < WINDOW
    if full:
        target.append(tokenizer.eos_token_id)
    return context, target[:WINDOW], full


def surprisal(model, context, target):
    """Negative log probability in bits, from raw logits before sampling.

    The tied output projection is expensive. Project just the positions
    predicting observed tokens, accumulating cross entropy in float32.
    """
    import mlx.core as mx
    import mlx.nn as nn

    ids = mx.array([context + target])
    hidden = model.model(ids[:, :-1])[:, len(context) - 1 :, :]
    logits = model.model.embed_tokens.as_linear(hidden).astype(mx.float32)
    loss = nn.losses.cross_entropy(logits, ids[:, len(context) :], reduction="sum")
    bits = float(loss.item()) / math.log(2)
    if not math.isfinite(bits) or bits < 0:
        raise ValueError("Invalid held-out log loss")
    return bits


def paired_interval(diffs, counts):
    """Descriptive percentile interval, resampling whole matched situations."""
    if len(diffs) < 8:
        return None
    rng = random.Random(731)
    estimates = []
    for _ in range(2000):
        indices = rng.choices(range(len(counts)), k=len(counts))
        estimates.append(
            sum(diffs[i] for i in indices) / sum(counts[i] for i in indices)
        )
    q = quantiles(estimates, n=40, method="inclusive")
    return [q[0], q[-1]]


class Accumulator:
    """One score per situation per mode, independent of the number of draws."""

    def __init__(self):
        self._rows = defaultdict(list)

    def record(self, mode, model, tokenizer, prompt, answer):
        context, target, full = encode(tokenizer, prompt, answer)
        self._rows[mode].append((surprisal(model, context, target), len(target), full))

    def attach(self, modes):
        if not self._rows:
            return
        if set(modes) != set(self._rows) or "base" not in modes:
            raise ValueError("Missing backtest scores")
        base = self._rows["base"]
        counts = [r[1] for r in base]
        tokens = sum(counts)
        for name, rows in self._rows.items():
            if [r[1] for r in rows] != counts or modes[name]["situations"] != len(rows):
                raise ValueError("Unpaired backtest scores")
            diffs = [r[0] - ref[0] for r, ref in zip(rows, base, strict=True)]
            modes[name].update(
                bits_per_token=sum(r[0] for r in rows) / tokens,
                scored_tokens=tokens,
                scored_situations=len(rows),
                truncated_replies=sum(not r[2] for r in rows),
                better_than_base=sum(d < 0 for d in diffs),
                delta_bits=sum(diffs) / tokens,
                delta_interval95=paired_interval(diffs, counts)
                if name != "base"
                else None,
            )
