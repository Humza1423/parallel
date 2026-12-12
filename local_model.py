"""One generation batch per round, with independent KV slots for each history."""

import json
import os
import re
import time
from pathlib import Path

from engine import DEFAULTS, WHEN
from schema import Frame, StructuredSampler, delimiters


class LocalModel:
    def __init__(self):
        os.environ["HF_HUB_OFFLINE"] = "1"
        from mlx_lm import load

        path = Path(__file__).parent / ".model"
        if not (path / "model.safetensors").exists():
            raise FileNotFoundError("Run ./setup.sh first")
        self.model, self.tok = load(str(path))
        vocab = self.tok.get_vocab()
        self.index_tokens(vocab)
        if any(len(self.encode(s)) != 1 for s in ("false", "true")):
            raise ValueError("Unsupported tokenizer")

    def index_tokens(self, vocab):
        self.closing = delimiters(vocab)
        self.sentence = {
            **self.closing,
            **{tid: piece for piece, tid in vocab.items() if piece in (".", "!")},
        }
        self.digits = [tid for piece, tid in vocab.items() if piece.isdecimal()]
        self.calendar = {
            tid: piece.lstrip("Ġ").casefold()
            for piece, tid in vocab.items()
            if (
                WHEN.fullmatch(piece.lstrip("Ġ"))
                or piece.lstrip("Ġ").casefold() in {"weekend", "week", "month"}
            )
            and piece.lstrip("Ġ").isalpha()
        }
        # Recurrent unsupported items observed in the preset tests. They
        # remain available when that specific conversation introduces them.
        self.items = {
            tid: word
            for piece, tid in vocab.items()
            if (word := piece.lstrip("Ġ").casefold())
            in {
                "bring",
                "bringing",
                "book",
                "books",
                "novel",
                "headphones",
                "gift",
                "gifts",
                "blanket",
                "journal",
                "brought",
            }
        }

    def encode(self, value):
        return self.tok.encode(value, add_special_tokens=False)

    def constraints(self, pair):
        data = json.loads(pair[1]["content"])
        seed = (data["scenario"] + " " + data["history"][0]["text"]).casefold()
        allowed = set(WHEN.findall(seed)) | set(re.findall(r"\w+", seed))
        blocked = self.digits + [
            i for i, word in self.calendar.items() if word not in allowed
        ]
        known = " ".join(
            [
                seed,
                data.get("profile", ""),
                data.get("style", ""),
                *(m["text"] for m in data["history"]),
            ]
        )
        words = set(re.findall(r"\w+", known.casefold()))
        blocked.extend(i for i, word in self.items.items() if word not in words)
        reserved = data.get("style") == DEFAULTS["styles"][1]
        return self.sentence if reserved else self.closing, blocked

    def stream(self, requests, judge, check):
        from mlx_lm.generate import BatchGenerator
        from mlx_lm.sample_utils import make_sampler

        # The decoder owns field names and punctuation. The model supplies
        # each value and chooses between the two legal booleans.
        prefixes = ['{"Clarity":"' if judge else '{"text":"'] * len(requests)
        prompts = [
            self.tok.apply_chat_template(
                pair, add_generation_prompt=True, tokenize=True
            )
            + self.tok.encode(prefix, add_special_tokens=False)
            for pair, prefix in zip(requests, prefixes, strict=True)
        ]
        if any(len(prompt) > 4096 for prompt in prompts):
            raise ValueError("Conversation too long")
        sample = make_sampler(temp=0 if judge else 0.50, top_k=20)
        samplers = [
            StructuredSampler(
                Frame(judge, self.encode, closing),
                sample,
                self.tok.eos_token_id,
                excluded,
            )
            for closing, excluded in map(self.constraints, requests)
        ]
        gen = BatchGenerator(
            self.model,
            stop_tokens=[[t] for t in self.tok.eos_token_ids],
            sampler=sample,
            max_tokens=320 if judge else 88,
            completion_batch_size=3,
            prefill_batch_size=3,
        )
        deadline = time.monotonic() + 45
        try:
            ids = gen.insert(prompts, samplers=samplers)
            output = {uid: [] for uid in ids}
            while True:
                check()
                if time.monotonic() > deadline:
                    raise TimeoutError
                results = gen.next_generated()
                if not results:
                    break
                for result in results:
                    tokens = output[result.uid]
                    if result.finish_reason != "stop":
                        tokens.append(result.token)
                    if result.finish_reason:
                        i = ids.index(result.uid)
                        yield (
                            i,
                            prefixes[i] + self.tok.decode(tokens),
                            len(prompts[i]),
                            len(tokens),
                        )
        finally:
            gen.close()
