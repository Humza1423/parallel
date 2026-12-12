# Parallel

**[Rayan Ali](https://github.com/rayanali2) + [Hamzah Ali](https://github.com/Humza1423)**

One fictional opening text. Three versions of Jules. Each version talks to its own copy of Sam. Scrub the conversations side by side, inspect a reading of each exchange and jump back to the message behind it.

![Parallel in Chrome, with three generated conversations paused at the same turn](docs/hero.png)

## Run on an Apple silicon Mac

Use Python 3.12 and allow space for the virtual environment and the 2.26 GB model. Installation downloads packages and public weights. Generation runs locally with MLX.

```sh
./setup.sh
.venv/bin/python server.py
```

Open [localhost](http://127.0.0.1:7385) and choose **Run simulation**. No API key, provider account, Node installation or custom environment variable is required. Use `--port 7390` if the port is busy. For a failed model load, rerun setup and restart. Stop with Control-C.

**Try it.** Choose **Edit setup**, change Sam's opening, adjust a style and select 4–12 turns. Apply and run. The slider shows the conversation through a selected turn. **Latest** resumes following new messages. **Compare** shows five observations per completed branch. Select any note for its source or export JSON. Stop preserves received messages. Editing or launching a new run clears the prior view.

[Mobile capture](docs/mobile.png) · [Evidence view](docs/hero-notes.png) · [Engineering notes](docs/case-study.md)

## How it works

1. The loopback Python server serves three static UI files and streams newline-delimited JSON from `POST /run`. A single worker owns the model. A concurrent run receives HTTP 409. Disconnects and `POST /cancel` with the run ID signal that worker.
2. `engine.py` owns separate histories and chooses each speaker. Only Jules receives a style override. Each round sends one prompt per active branch to the MLX batch generator. Responses can complete in any order. The next round waits for the batch, including one permitted retry for invalid structure.
3. `local_model.py` limits each prompt to 4,096 tokens. Replies have an 88-token cap, evaluations 320. The engine limits an experiment to 12 turns × 3 branches, plus three reviews, with at most two attempts per item. Batch and experiment deadlines are 45 and 180 seconds, checked between generation steps. Native calls cannot be interrupted mid-step.
4. A separate pass over each finished transcript receives the scenario and selected source messages, without style labels. Clarity uses the first reply, reciprocity the third turn when available, boundaries the first matching lexical cue or the midpoint, tension the final turn and tone the last Jules text. The engine binds and verifies source IDs itself. The browser takes quoted text from the transcript. These are reading prompts. The model can repeat itself, contradict details or misinterpret the text.
5. Metrics count prompt tokens and decoded non-stop output tokens of returned attempts, including malformed replies. A cancelled batch can have partially decoded tokens outside those totals. A generation count refers to individual prompt rows across batches.

## Scope and privacy

Fictional input only. These simulated conversations cannot establish anyone's feelings or predict an outcome. The app has no private imports, profile extraction, real messaging, forked experiments or account storage. Basic email, handle and phone masking is incomplete. Keep sensitive data out of it. Reload discards the visible run. Explicitly saved JSON includes setup and transcripts. There is no app-level transcript logging or tracking.

Keep this service on loopback. It has no user authentication or multi-tenant isolation. Hosting would require a separate service design, privacy review, authentication and resource controls. The tested deployment is a single Apple silicon Mac.

## Verification

```sh
python3 -m unittest discover -s tests -v
python3 -m venv .venv-qa
.venv-qa/bin/pip install playwright==1.66.0 ruff==0.17.7
.venv-qa/bin/ruff check .
.venv-qa/bin/ruff format --check .
node --check ui/app.js
# With Google Chrome installed and the server running on 7385
.venv-qa/bin/python tests/browser.py /tmp/parallel-screens
# For a normal-speed H.264 capture, install FFmpeg and the Playwright recorder
.venv-qa/bin/playwright install ffmpeg
.venv-qa/bin/python tests/record.py /tmp/parallel-demo.mp4
```

[Captured browser metrics](docs/chrome-results.txt). Unit tests use test doubles. Browser checks and recordings use actual inference. Generated text and timings vary. An early conversational close or invalid output can fail a full-length capture.

## Sources

[MLX LM](https://github.com/ml-explore/mlx-lm) supplies inference and batching. [MLX Community's 4-bit Qwen3-4B-Instruct-2507](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b) derives from [Qwen's original model](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) under Apache 2.0. The weights are downloaded separately and checked against the SHA-256 in `setup.sh`. System fonts and original SVG drawings. See [AUTHORS](AUTHORS.md) and [LICENSE](LICENSE).
