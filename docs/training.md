# Local backtests, optional adaptation and blind review

Rayan Ali + Hamzah Ali

Use only a conversation both people authorize for this purpose. Training is optional. Keep an adapter inactive until review passes. A trained adapter may reproduce identifying details. Treat it, its metadata, private comparison pairs and answer keys as sensitive. These modules never write transcript files, checkpoints or weights. The application owns encrypted persistence. Memory cleanup cannot guarantee erasure from RAM, swap, crash reports or terminal history.

## Backtest a voice before training

Select either participant in a built-in story or a conversation imported with both people's permission. At least three sessions must contain a reply by the selected voice. A gap of six hours starts a new session. The smallest eligible history gives one session for memory, one reserved for validation and one for testing. A single result is illustrative. It gives little evidence about future conversations.

A backtest loads fresh base weights and compares three prompts on the same situations. Base sees recent context. Profile adds a style summary. Retrieval also supplies matched examples. Profile and examples come only from the oldest split. Manual corrections and installed adapters stay out. The reference reply is withheld from prompts and generation and is used only for scoring. Backtests never train, activate or replace an adapter.

The authenticated local API supports these operations.

| Request | Behavior |
| --- | --- |
| `GET /api/conversations/{cid}` | `backtests.self` and `backtests.partner` give eligibility, sessions and reply counts. Eligible entries include split counts before context deduplication. The original conversation remains visible to its owner. |
| `POST /api/backtests` | Send `{"conversationId":"maya","speaker":"self","limit":8,"repeats":2}`. Returns `{"id":"…"}`. Choose `self` or `partner`. Defaults are eight situations and two draws per mode, with ranges 1–64 and 1–5. |
| `GET /api/training/jobs/{id}` | Poll for `queued`, `running`, `completed`, `cancelled` or `failed`. A completed job includes its aggregate report. |
| `POST /api/training/jobs/{id}/cancel` | Stop queued or running work. A cancelled job publishes no comparison pairs. |
| `GET /api/training/jobs/{id}/review` | Get the aggregate report and next blind pair, or `null` for the pair when voting is complete. |
| `POST /api/training/jobs/{id}/review` | Submit `{"id":"<pair id>","choice":"tie"}` or choose `a` or `b`. Reusing a vote fails. |
| `POST /api/training/jobs/{id}/evaluate` | Evaluate a separately trained, inactive candidate. Accepts the same optional `limit` and `repeats`, or an empty request. A finished review cannot be rerolled. |

Completed reports and unfinished votes survive restart in the encrypted vault. Editing a style correction leaves completed reports intact. Excluding messages, replacing history, deleting a conversation or revoking training permission removes its stored evaluations. Restarting during generation marks the job failed.

## Training boundary

`training.train(messages, speaker, progress, check)` returns safetensors bytes and a JSON-compatible metadata dictionary. The input is a list of messages with unique IDs, speakers `self` or `partner`, millisecond timestamps and nonempty text. The caller must verify consent. Only Qwen3-4B-Instruct-2507 at the local 4-bit checkpoint installed by setup.sh is supported.

- Stable timestamp order. A gap of six hours or more starts a session. Consecutive bubbles by one speaker within 90 seconds form one turn, separated by newlines. A session opener lacks an incoming context and cannot be a target. Require 100 eligible **reply turns** by the selected speaker across at least three sessions.
- Divide eligible sessions chronologically at 70% and 85%, rounding down and reserving at least one for each split. Counts are by session, so reply counts can vary. Use at most eight preceding messages within the same session. The validation segment measures loss before and after training. The final test segment never enters optimization, validation, profiling or the retrieval index.
- One pass, batch one, Adam at 1e-5, gradient norm clipped to 1, MLX seed 42. Freeze quantized weights and train rank-eight query and value adapters in the last eight layers, scale 16. The 655,360 trainable parameters are FP32. Keep the sequence within 2,048 tokens by trimming the prompt from the left. Reject targets that leave fewer than 64 prompt tokens.
- The last prompt state predicts the first response token. Only response tokens and the assistant stop token contribute to cross-entropy. Slicing hidden states before projecting them to the vocabulary avoids prompt logits. Progress includes stage, step, total and optional loss. Cancellation is cooperative between examples and generation steps.
- `training.apply(model, payload, meta)` checks format, config, digest, tensor names, shapes and finite FP32 values. It attaches the deltas to a fresh local model in place. Discard that model if loading fails. Serialize model work because MLX sampling uses global state.

## Offline evaluation

`benchmark.evaluate(messages, speaker, adapter=None, limit=8, repeats=2)` takes the training tuple as its optional third argument. It also accepts progress and cancellation callbacks. Evaluation checks speaker and history digests before using a candidate. It compares base, training-only profile, training-only retrieval plus profile and the same retrieval prompt with the adapter attached. Each test session supplies at most its last eligible reply. Duplicate normalized contexts count once. The historical reply is used only for metrics. MLX receives seed 730 + 5 × zero-based situation + zero-based draw, shared across modes. GPU runs may still differ.

Each mode reports mean word count, absolute word-count error, multiset token F1 against the actual response, question-mark agreement, repeated trigram fraction, empty/end rate and copying rate. Copying flags an exact normalized training message of four or more word tokens or any contiguous eight-word match inside a training message from either speaker. This lexical heuristic misses paraphrases, many short fragments and unsegmented scripts. It cannot certify privacy or identity.

After drawing replies, each mode also scores the observed next reply once per situation using teacher forcing. Lower bits per token means the model assigned higher probability to the observed reply. Negative `delta_bits` favors that mode over base. The score uses up to 128 tokens, including an end token when space permits. It measures raw model probabilities before sampling controls. When at least eight matched situations are available, a descriptive 95% interval uses 2,000 paired bootstrap draws by situation. Repeats never multiply the amount of evidence. Similar sessions can remain correlated.

A backtest pairs retrieval with base. A trained evaluation pairs the adapter with retrieval. The two sides are randomized. One common repeat slot is sampled per distinct situation. `next_pair()` exposes only the context, random ID and two answers. `judge(id, choice)` consumes one vote using `a`, `b` or `tie`. Identical answers count as ties. The report hides win and loss counts until all votes are in. It contains aggregate scores, so consult the comparisons first to reduce bias. The private `to_dict()` payload contains answer keys and messages. Encrypt and authenticate it before storage and use `benchmark.restore(payload)` only on trusted decrypted data.

`promote()` requires all votes, at least eight situations, a two-sided 95% Wilson lower bound above 50% for adapter wins with ties counted as non-wins, and no higher copying rate than retrieval. Repeats never multiply the vote count. Eight votes need at least seven wins. Correlated conversations, subjective judgments and sample selection limit interpretation. Passing makes activation eligible. It does not activate the adapter.

## Verification

After local model setup, run these commands from this checkout. The CLI reads a JSON list on stdin and emits aggregates only. It cannot promote an adapter or persist a session. Omit the opt-in flag for the three unadapted paths.

```sh
.venv/bin/python -m pytest -q tests/test_backtests.py tests/test_training.py
.venv/bin/python - <<'PY' | .venv/bin/python benchmark.py --speaker self --limit 2 --repeats 2 --train-with-consent
import json
rows = []
for i in range(100):
    pair = [("partner", f"What about a walk on day {i}?"),
            ("self", f"sure, let's walk on day {i}")]
    for j, (speaker, text) in enumerate(pair):
        rows.append(dict(id=f"{i}-{j}", speaker=speaker, text=text,
                         timestamp=1760000000000+i*86400000+j*60000))
print(json.dumps(rows))
PY
```

The original adaptation run on Apple M5 passed 13 targeted tests. The real model smoke below was recorded during development. The shared prompt and sampling code changed during integration. The command above exercises the installed revision and should not be expected to reproduce these values exactly.

A real API smoke using these generated daily exchanges trained on 70 sessions and 760 supervised tokens. Validation used 15 sessions and the test pool had 15. Validation loss fell from 3.8260 to 0.0000197 on an intentionally trivial repeated template. The full train-and-evaluate run lasted 140.96 seconds under shared load with 3.10 GB peak MLX allocations. The semantic plus lexical memory path was active. Two test situations with two draws and four modes produced 16 completions.

| Mode | Mean words | Token F1 | Copy rate |
| --- | ---: | ---: | ---: |
| Base | 60.5 | 0.102 | 0 |
| Profile | 7 | 1.000 | 0 |
| Retrieval | 7 | 1.000 | 0 |
| Retrieval with adapter | 7 | 1.000 | 0 |

The adapter showed no advantage over the two simpler personalized prompts on this fixture. Changing a day number escapes the short-message copying check. Zero human votes were collected and promotion stayed blocked. A separate model reload check recovered the same validation loss from 2,624,880 in-memory adapter bytes. No personal histories were used.
