"""One opt-in in-memory QLoRA pass. No dataset, checkpoint or adapter files."""

import gc
import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

FORMAT = "parallel-qwen3-4b-qlora-v1"
CONFIG = {
    "base": "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b",
    "layers": 8,
    "rank": 8,
    "scale": 16.0,
    "learning_rate": 1e-5,
    "max_tokens": 2048,
    "epochs": 1,
    "batch": 1,
    "bits": 4,
    "seed": 42,
}
GAP = 6 * 60 * 60 * 1000
MIN_TURNS = 100


@dataclass(frozen=True)
class Case:
    start: int
    stop: int
    response: str


@dataclass
class Split:
    messages: list
    train: list
    validation: list
    test: list
    training_end: int
    digest: str

    def context(self, case):
        return self.messages[max(case.start, case.stop - 8) : case.stop]


def boundaries(count):
    """Session boundaries shared by the availability preview and the actual split."""
    a = min(count - 2, max(1, 70 * count // 100))
    return a, min(count - 1, max(a + 1, 85 * count // 100))


def backtest_info(messages):
    """Count reply transitions without materializing any texts or fingerprints."""
    counts = {"self": [], "partner": []}
    previous = None
    seen = set()
    for msg in sorted(messages, key=lambda row: row["timestamp"]):
        if previous is None or msg["timestamp"] - previous["timestamp"] >= GAP:
            seen.clear()
        elif msg["speaker"] != previous["speaker"]:
            speaker = msg["speaker"]
            if speaker not in seen:
                counts[speaker].append(0)
                seen.add(speaker)
            counts[speaker][-1] += 1
        previous = msg
    result = {}
    for speaker, sessions in counts.items():
        n = len(sessions)
        state = {"eligible": n >= 3, "sessions": n, "replies": sum(sessions)}
        if n >= 3:
            a, b = boundaries(n)
            state.update(
                train_sessions=a,
                validation_sessions=b - a,
                test_sessions=n - b,
                train_count=sum(sessions[:a]),
                validation_count=sum(sessions[a:b]),
                holdout_count=sum(sessions[b:]),
            )
        result[speaker] = state
    return result


def split(messages, speaker, minimum=MIN_TURNS):
    """Use whole chronological sessions. Consecutive bubbles form a single reply."""
    if speaker not in ("self", "partner"):
        raise ValueError("Select a speaker")
    rows = []
    ids = set()
    for msg in messages:
        if (
            not isinstance(msg, dict)
            or type(msg.get("timestamp")) is not int
            or not 0 <= msg["timestamp"] < 253402300800000
            or msg.get("speaker") not in ("self", "partner")
            or not isinstance(msg.get("text"), str)
            or not msg["text"].strip()
            or type(msg.get("id")) not in (str, int)
            or not str(msg["id"]).strip()
            or str(msg["id"]) in ids
        ):
            raise ValueError("Invalid or duplicate message")
        ids.add(str(msg["id"]))
        rows.append({key: msg[key] for key in ("timestamp", "speaker", "id", "text")})
    rows.sort(key=lambda m: m["timestamp"])
    groups = []
    i = 0
    while i < len(rows):
        start = i
        cases = []
        while i < len(rows):
            first = i
            i += 1
            while (
                i < len(rows)
                and rows[i]["speaker"] == rows[first]["speaker"]
                and rows[i]["timestamp"] - rows[i - 1]["timestamp"] <= 90_000
            ):
                i += 1
            if (
                rows[first]["speaker"] == speaker
                and first > start
                and rows[first - 1]["speaker"] != speaker
            ):
                cases.append(
                    Case(start, first, "\n".join(r["text"] for r in rows[first:i]))
                )
            if i == len(rows) or rows[i]["timestamp"] - rows[i - 1]["timestamp"] >= GAP:
                break
        if cases:
            groups.append(cases)
    if sum(map(len, groups)) < minimum:
        raise ValueError(f"Need at least {minimum} reply turns for this speaker")
    if len(groups) < 3:
        raise ValueError("Need at least three sessions containing replies")
    a, b = boundaries(len(groups))

    def flatten(part):
        return [case for group in part for case in group]

    fingerprint = hashlib.sha256(speaker.encode())
    for row in rows:
        fingerprint.update(json.dumps(row, separators=(",", ":")).encode())
    digest = fingerprint.hexdigest()
    return Split(
        rows,
        flatten(groups[:a]),
        flatten(groups[a:b]),
        flatten(groups[b:]),
        groups[a][0].start,
        digest,
    )


def load_base():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from mlx_lm import load

    path = Path(__file__).resolve().parent / ".model"
    if not (path / "model.safetensors").is_file():
        raise FileNotFoundError("Run setup.sh to install local Qwen weights")
    return load(str(path))


def _attach(model):
    import mlx.nn as nn
    from mlx.utils import tree_flatten
    from mlx_lm.tuner import linear_to_lora_layers

    if (
        model.model_type != "qwen3"
        or len(model.layers) != 36
        or not model.args.tie_word_embeddings
        or model.args.hidden_size != 2560
    ):
        raise ValueError("Expected fresh Qwen3-4B weights")
    for block in model.layers[-CONFIG["layers"] :]:
        for layer in (block.self_attn.q_proj, block.self_attn.v_proj):
            if (
                not isinstance(layer, nn.QuantizedLinear)
                or layer.bits != CONFIG["bits"]
            ):
                raise ValueError("Expected unmodified 4-bit projections")
    model.freeze()
    linear_to_lora_layers(
        model,
        CONFIG["layers"],
        {
            "rank": CONFIG["rank"],
            "scale": CONFIG["scale"],
            "dropout": 0.0,
            "keys": ["self_attn.q_proj", "self_attn.v_proj"],
        },
    )
    params = dict(tree_flatten(model.trainable_parameters()))
    if len(params) != 32 or any(
        not key.endswith((".lora_a", ".lora_b")) for key in params
    ):
        raise RuntimeError("Unexpected trainable parameter set")
    return params


def _export(model):
    import numpy as np
    from mlx.utils import tree_flatten
    from safetensors.numpy import save

    arrays = {
        k: np.asarray(v, dtype=np.float32)
        for k, v in tree_flatten(model.trainable_parameters())
    }
    if not all(np.isfinite(a).all() for a in arrays.values()):
        raise ValueError("Non-finite adapter")
    if not any(a.any() for k, a in arrays.items() if k.endswith(".lora_b")):
        raise ValueError("No adapter updates")
    return save(arrays)


def apply(model, adapter_bytes, meta):
    """Attach validated in-memory deltas to a fresh local model. Discard on error."""
    if (
        not isinstance(meta, dict)
        or meta.get("format") != FORMAT
        or meta.get("config") != CONFIG
        or not isinstance(adapter_bytes, bytes)
        or not 0 < len(adapter_bytes) <= 4_000_000
        or hashlib.sha256(adapter_bytes).hexdigest() != meta.get("sha256")
    ):
        raise ValueError("Invalid or incompatible adapter")
    import mlx.core as mx
    import numpy as np
    from safetensors.numpy import load

    arrays = load(adapter_bytes)
    params = _attach(model)
    if arrays.keys() != params.keys() or any(
        a.shape != params[k].shape or a.dtype != np.float32 or not np.isfinite(a).all()
        for k, a in arrays.items()
    ):
        raise ValueError("Unexpected adapter tensors")
    model.load_weights([(k, mx.array(a)) for k, a in arrays.items()], strict=False)
    model.eval()
    mx.eval(model.parameters())
    return model


def tokenize(tokenizer, prompt, response):
    """The only supervised targets are the response tokens and the assistant stop."""
    prefix = list(
        tokenizer.apply_chat_template(
            prompt, add_generation_prompt=True, tokenize=True, enable_thinking=False
        )
    )
    target = list(
        tokenizer.encode(response.replace("<|", "‹|"), add_special_tokens=False)
    ) + [tokenizer.eos_token_id]
    if not prefix or len(target) < 2 or len(target) > CONFIG["max_tokens"] - 64:
        raise ValueError("Reply cannot fit the response training window")
    prefix = prefix[-(CONFIG["max_tokens"] - len(target)) :]
    return prefix + target, len(prefix)


def _loss(model, seq, offset):
    import mlx.nn as nn

    # Shift exactly once. The last prompt state predicts the first reply token.
    # Slice BEFORE the tied output projection so no prompt logits need storage.
    hidden = model.model(seq[:, :-1])[:, offset - 1 :, :]
    logits = model.model.embed_tokens.as_linear(hidden)
    return nn.losses.cross_entropy(logits, seq[:, offset:], reduction="mean")


def _examples(data, cases, speaker, tokenizer, check):
    from simulation import build_prompt

    for case in cases:
        check()
        history = data.context(case)
        prompt = build_prompt(history, None, speaker, [], mode="base")
        yield tokenize(tokenizer, prompt, case.response)


def _validate(model, tokenizer, data, speaker, progress, check, stage):
    import mlx.core as mx

    model.eval()
    total = 0
    tokens = 0
    for i, (seq, offset) in enumerate(
        _examples(data, data.validation, speaker, tokenizer, check), 1
    ):
        loss = float(_loss(model, mx.array([seq]), offset).item())
        if not math.isfinite(loss):
            raise ValueError("Invalid validation loss")
        count = len(seq) - offset
        total += loss * count
        tokens += count
        progress(
            {
                "stage": stage,
                "step": i,
                "total": len(data.validation),
                "loss": total / tokens,
            }
        )
    return total / tokens


def _fit(model, tokenizer, data, speaker, progress, check):
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim

    base_loss = _validate(model, tokenizer, data, speaker, progress, check, "baseline")
    check()
    mx.random.seed(CONFIG["seed"])
    params = _attach(model)
    count = sum(int(p.size) for p in params.values())
    optimizer = optim.Adam(learning_rate=CONFIG["learning_rate"])
    step = nn.value_and_grad(model, _loss)
    model.train()
    loss_sum = 0
    supervised = 0
    for i, (seq, offset) in enumerate(
        _examples(data, data.train, speaker, tokenizer, check), 1
    ):
        loss, grads = step(model, mx.array([seq]), offset)
        grads, norm = optim.clip_grad_norm(grads, 1.0)
        optimizer.update(model, grads)
        mx.eval(model.trainable_parameters(), optimizer.state, loss, norm)
        scalar = float(loss.item())
        if not math.isfinite(scalar) or not math.isfinite(float(norm.item())):
            raise ValueError("Non-finite training update")
        tokens = len(seq) - offset
        loss_sum += scalar * tokens
        supervised += tokens
        progress(
            {"stage": "training", "step": i, "total": len(data.train), "loss": scalar}
        )
    check()
    validation = _validate(
        model, tokenizer, data, speaker, progress, check, "validation"
    )
    check()
    payload = _export(model)
    meta = {
        "format": FORMAT,
        "config": dict(CONFIG),
        "speaker": speaker,
        "source_sha256": data.digest,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "train_count": len(data.train),
        "validation_count": len(data.validation),
        "holdout_count": len(data.test),
        "steps": len(data.train),
        "parameters": count,
        "supervised_tokens": supervised,
        "train_loss": loss_sum / supervised,
        "base_loss": base_loss,
        "validation_loss": validation,
    }
    check()
    return payload, meta


def train(messages, speaker, progress, check):
    """Train in a single model worker. The caller owns consent, encryption and promotion."""
    check()
    data = split(messages, speaker)
    progress({"stage": "loading", "step": 0, "total": len(data.train)})
    check()
    import mlx.core as mx

    model, tokenizer = load_base()
    try:
        check()
        return _fit(model, tokenizer, data, speaker, progress, check)
    finally:
        del model, tokenizer
        gc.collect()
        mx.clear_cache()
