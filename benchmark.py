"""Local, chronological next-turn evaluation. CLI stdout is aggregate-only."""

import argparse
import copy
import gc
import json
import math
import re
import secrets
import sys
from collections import Counter
from statistics import mean

import training

MIN_VOTES = 8
SEED = 730
VERSION = "parallel-review-v1"


def words(text):
    return re.findall(r"\w+", text.casefold())


def grams(tokens, n):
    return {tuple(tokens[j : j + n]) for j in range(len(tokens) - n + 1)}


def copy_index(rows, candidates=None):
    """Index historical fragments from both speakers. Never add test answers."""
    # Bound index growth by the generated sample, not the size of a long archive.
    observed = [words(text) for text in candidates] if candidates is not None else None
    expected = {tuple(t) for t in observed} if observed is not None else None
    windows = (
        {w for t in observed for w in grams(t, 8)} if observed is not None else None
    )
    fragments = set()
    exact = set()
    for row in rows:
        tokens = words(row["text"])
        if len(tokens) >= 4 and (expected is None or tuple(tokens) in expected):
            exact.add(tuple(tokens))
        pieces = grams(tokens, 8)
        fragments.update(pieces if windows is None else pieces & windows)
    return exact, fragments


def measure(text, answer, index):
    current, reference = words(text), words(answer)
    exact, fragments = index
    overlap = sum((Counter(current) & Counter(reference)).values())
    n = max(0, len(current) - 2)
    return {
        "word_count": len(current),
        "length_error": abs(len(current) - len(reference)),
        "token_f1": 2 * overlap / max(1, len(current) + len(reference)),
        "question_match": int(("?" in text) == ("?" in answer)),
        "copy_rate": int(
            tuple(current) in exact or bool(grams(current, 8) & fragments)
        ),
        "repeated_trigrams": (n - len(grams(current, 3))) / max(1, n),
        "empty_rate": int(not text.strip() or text.strip() == "<end>"),
    }


def lower95(wins, total):
    if not total:
        return 0.0
    z = 1.959963984540054
    rate = wins / total
    return (
        rate
        + z * z / (2 * total)
        - z * math.sqrt((rate * (1 - rate) + z * z / (4 * total)) / total)
    ) / (1 + z * z / total)


class Session:
    """Expose the masked question separately from private answer keys."""

    def __init__(self, modes, pairs, key, repeats, adapter_sha256=None):
        self.modes = modes
        self.pairs = pairs
        self._key = key
        self._votes = {}
        self.repeats = repeats
        self.adapter_sha256 = adapter_sha256
        self.experiment = {}

    def next_pair(self):
        return next(
            (copy.deepcopy(p) for p in self.pairs if p["id"] not in self._votes), None
        )

    def judge(self, pair_id, choice):
        if (
            not isinstance(pair_id, str)
            or pair_id not in self._key
            or pair_id in self._votes
            or choice not in ("a", "b", "tie")
        ):
            raise ValueError("Invalid or already reviewed comparison")
        pair = next(p for p in self.pairs if p["id"] == pair_id)
        self._votes[pair_id] = (
            "tie" if pair["a"].strip() == pair["b"].strip() else choice
        )
        return self.report()

    def report(self):
        total = len(self.pairs)
        judged = len(self._votes)
        wins = sum(v == self._key[k] for k, v in self._votes.items())
        bound = lower95(wins, judged)
        trained = self.adapter_sha256 is not None and "adapter" in self.modes
        if not trained:
            reason = (
                "Finish the blind comparisons."
                if judged < total
                else "Backtest only. No adapter was trained."
            )
        elif not total:
            reason = "No test situations available."
        elif judged < total:
            reason = "Finish the blind comparisons."
        elif total < MIN_VOTES:
            reason = "At least eight distinct test situations are required."
        elif self.modes["adapter"]["copy_rate"] > self.modes["retrieval"]["copy_rate"]:
            reason = "The adapter copied more training text than retrieval."
        elif bound <= 0.5:
            reason = "The lower 95% Wilson bound must exceed 50%."
        else:
            reason = None
        return {
            "modes": copy.deepcopy(self.modes),
            "experiment": copy.deepcopy(self.experiment),
            "judged": judged,
            "total": total,
            "required": MIN_VOTES if trained else total,
            "candidate": "adapter" if trained else "retrieval",
            "baseline": "retrieval" if trained else "base",
            "repeats": self.repeats,
            # Do not reveal the identity of a winner while review is pending.
            "wins": wins if judged == total else None,
            "losses": sum(
                v != "tie" and v != self._key[k] for k, v in self._votes.items()
            )
            if judged == total
            else None,
            "ties": sum(v == "tie" for v in self._votes.values()),
            "lower95": bound if judged == total else None,
            "promote": reason is None,
            "reason": reason or "Passed blind review and copying checks.",
        }

    def promote(self):
        return self.report()["promote"]

    def to_dict(self):
        """Private, JSON-compatible payload. Encrypt before storing. Never return to client."""
        return copy.deepcopy(
            {
                "version": VERSION,
                "experiment": self.experiment,
                "modes": self.modes,
                "pairs": self.pairs,
                "key": self._key,
                "votes": self._votes,
                "repeats": self.repeats,
                "adapter_sha256": self.adapter_sha256,
            }
        )


def restore(data):
    """Reconstruct an authenticated private payload and recompute eligibility."""
    obj = copy.deepcopy(data)
    if obj.get("version") != VERSION:
        raise ValueError("Unknown review format")
    review = Session(
        obj["modes"], obj["pairs"], obj["key"], obj["repeats"], obj["adapter_sha256"]
    )
    if (
        len(review.pairs) != len(review._key)
        or {p["id"] for p in review.pairs} != set(review._key)
        or any(v not in ("a", "b") for v in review._key.values())
    ):
        raise ValueError("Invalid answer key")
    review.experiment = obj["experiment"]
    for pair_id, choice in obj["votes"].items():
        review.judge(pair_id, choice)
    return review


def situations(data, limit):
    """Latest reply per test session. Repeated identical contexts count only once."""
    by_session = {case.start: case for case in data.test}
    unique = {}
    for case in by_session.values():
        context = data.context(case)
        key = tuple(
            (m["speaker"], " ".join(m["text"].casefold().split())) for m in context
        )
        unique.setdefault(key, case)
    return list(unique.values())[:limit]


def summarize(data, cases, outputs, repeats, adapter_hash):
    index = copy_index(
        data.messages[: data.training_end],
        (text for groups in outputs.values() for group in groups for text in group),
    )
    modes = {}
    for name, results in outputs.items():
        scores = [
            measure(text, case.response, index)
            for case, group in zip(cases, results, strict=True)
            for text in group
        ]
        metrics = {k: mean(row[k] for row in scores) for k in scores[0]}
        metrics.update(samples=len(scores), situations=len(cases))
        modes[name] = metrics
    pairs = []
    key = {}
    candidate, baseline = (
        ("adapter", "retrieval") if "adapter" in outputs else ("retrieval", "base")
    )
    if candidate in outputs and baseline in outputs:
        for i, case in enumerate(cases):
            # Draw one shared repeat slot independently of the generated content.
            slot = secrets.randbelow(repeats)
            a, b = outputs[candidate][i][slot], outputs[baseline][i][slot]
            pair_id = secrets.token_hex(12)
            side = secrets.choice(("a", "b"))
            if side == "b":
                a, b = b, a
            key[pair_id] = side
            context = [
                {"speaker": r["speaker"], "text": r["text"]} for r in data.context(case)
            ]
            pairs.append({"id": pair_id, "context": context, "a": a, "b": b})
    return Session(modes, pairs, key, repeats, adapter_hash)


def evaluate(
    messages,
    speaker,
    adapter=None,
    *,
    limit=8,
    repeats=2,
    progress=lambda p: None,
    check=lambda: None,
):
    """Score repeated draws against unseen situations. No writes or trainer invocation."""
    import scoring
    from history import Memory
    from simulation import build_prompt, generate

    if (
        type(limit) is not int
        or type(repeats) is not int
        or not 1 <= limit <= 64
        or not 1 <= repeats <= 5
    ):
        raise ValueError("Use 1–64 situations and 1–5 samples per mode")
    check()
    data = training.split(
        messages, speaker, minimum=training.MIN_TURNS if adapter else 1
    )
    cases = situations(data, limit)
    methods = ["base", "profile", "retrieval"]
    scores = scoring.Accumulator()
    adapter_hash = None
    if adapter is not None:
        payload, meta = adapter
        if meta.get("speaker") != speaker or meta.get("source_sha256") != data.digest:
            raise ValueError("This adapter belongs to a different speaker or history")
        adapter_hash = meta["sha256"]
        methods.append("adapter")
    total = len(methods) * len(cases) * repeats
    progress({"stage": "memory", "step": 0, "total": total})
    # Memory and copy detection can only use training messages.
    memory = Memory(data.messages[: data.training_end])
    check()
    outcomes = {}
    done = 0
    model, tokenizer = training.load_base()
    random_state = sys.modules.get("mlx.core")
    try:
        for method in methods:
            check()
            if method == "adapter":
                training.apply(model, payload, meta)
            results = []
            for case in cases:
                check()
                mode = "retrieval" if method == "adapter" else method
                prompt = build_prompt(
                    data.context(case), memory, speaker, [], mode=mode
                )
                samples = []
                for draw in range(repeats):
                    check()
                    if random_state:
                        random_state.random.seed(SEED + 5 * len(results) + draw)
                    [(index, text, _, _)] = generate(model, tokenizer, [prompt], check)
                    if index != 0 or not isinstance(text, str):
                        raise ValueError("Unexpected model response")
                    samples.append(text)
                    done += 1
                    progress({"stage": method, "step": done, "total": total})
                check()
                scores.record(method, model, tokenizer, prompt, case.response)
                results.append(samples)
            outcomes[method] = results
    finally:
        del model, tokenizer
        gc.collect()
        if "mlx.core" in sys.modules:
            sys.modules["mlx.core"].clear_cache()
    check()
    session = summarize(data, cases, outcomes, repeats, adapter_hash)
    scores.attach(session.modes)
    session.experiment = {
        "seed": SEED if random_state else None,
        "speaker": speaker,
        "memory": getattr(memory, "mode", None),
        "train_count": len(data.train),
        "validation_count": len(data.validation),
        "holdout_count": len(data.test),
        "train_sessions": len({c.start for c in data.train}),
        "validation_sessions": len({c.start for c in data.validation}),
        "test_sessions": len({c.start for c in data.test}),
    }
    check()
    return session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speaker", required=True, choices=("self", "partner"))
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument(
        "--train-with-consent",
        action="store_true",
        help="Opt into in-memory adapter training with permission from both people",
    )
    args = parser.parse_args()
    if sys.stdin.isatty():
        parser.error("Pipe a JSON list of authorized, normalized messages on stdin")
    try:
        messages = json.load(sys.stdin)
        adapter = (
            training.train(messages, args.speaker, lambda _: None, lambda: None)
            if args.train_with_consent
            else None
        )
        session = evaluate(
            messages, args.speaker, adapter, limit=args.limit, repeats=args.repeats
        )
        print(json.dumps(session.report(), allow_nan=False, indent=2))
    except Exception:
        parser.error(
            "Evaluation failed. Check normalized inputs, consent, session counts and local models."
        )


if __name__ == "__main__":
    main()
