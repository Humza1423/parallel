# Parallel

**[Rayan Ali](https://github.com/rayanali2) + [Hamzah Ali](https://github.com/Humza1423)**

Choose Maya, Tess or Nina. Each fictional partner starts with an opening text. Three versions of Jules reply independently. Watch both sides write back, rewind the conversation or try a different reply after a shared turn.

![Maya asks if Saturday still works](docs/maya.png)

[Meet Tess](docs/tess.png) · [Meet Nina](docs/nina.png)

Phone profiles · [Maya](docs/maya-mobile.png) · [Tess](docs/tess-mobile.png) · [Nina](docs/nina-mobile.png)

![Three generated conversations in Chrome](docs/hero.png)

## Run on an Apple silicon Mac

Use Python 3.12 and allow space for the virtual environment and the 2.26 GB model. Installation downloads packages and public weights. Generation runs locally with MLX.

```sh
./setup.sh
.venv/bin/python server.py
```

Open [localhost](http://127.0.0.1:7385) and choose **Try three replies**. No API key, provider account, Node installation or custom environment variable is required. Use `--port 7390` if the port is busy. For a failed model load, rerun setup and restart. Stop with Control-C.

**Try it.** Choose **Edit setup**, change the opening, adjust a style and select 4–12 turns. Apply and run. The slider shows the conversation through a selected turn. **Latest** resumes following new messages. **Compare** shows the average word count and the number of question marks in Jules’s replies alongside up to five model observations per branch. Adjacent question marks count as one. Select any note for its source or export JSON. Stop preserves received messages. Editing or launching a new run clears the prior view.

[Mobile capture](docs/mobile.png) · [Evidence view](docs/hero-notes.png) · [Engineering notes](docs/case-study.md)

## Optional writing style

Open **Edit setup → Calibrate writing style**. Confirm that both people gave permission or that the text is fictional. For a built-in example, choose **Try fictional text**. Use `Me: ` for your messages and `Partner: ` for the other side. Include at least two messages each. Indent continuation lines by two spaces. Remove names and contact details first.

**Review & clear text** discards the input and displays word counts, questions and line numbers for each side. Edit the suggested length and question pattern. Check either or both changes. **Use selected styles** can replace Warm for Jules or append a writing style to the shared partner profile. Inspect the editable fields and choose **Apply setup** before running. The scenario, names, Reserved and Direct stay unchanged.

[How calibration works and what stays in the tab](docs/calibration.md) · [Desktop](docs/calibration.png) · [Phone](docs/calibration-mobile.png)

## Fork one conversation

After the run finishes, move the slider to a turn and choose **Fork** in any completed column. You can also click an earlier text. Select the last shared turn, then edit the fictional scenario or Jules's communication style. Press **Run fork**. The original stays intact. The two sides show exact wording by speaker and turn. The highlight marks text differences, without judging which reply is better.

![The same shared prefix followed by two generated continuations](docs/fork-desktop.png)

**Latest** follows new messages. Move the replay slider to inspect earlier turns without more inference. **Export pair** includes the original, the alternative, configuration and any model reviews. One fork per original column stays in memory until replaced or until the page is reset, rerun or closed. An interrupted fork retains the received messages. [Phone layout](docs/fork-mobile.png) · [Fork test results](docs/fork-regression.txt)

The original must have completed its dialogue. You can branch after the opening or any nonfinal turn. The original turn cap still applies. A fork after turn two in a four-turn conversation has room for at most two new messages and one assessment, each with at most one retry. The same model generates both sides. Sampling alone can produce differences even when the instructions stay unchanged.

## How it works

1. The loopback Python server serves the UI, local portraits and fonts and streams newline-delimited JSON from `POST /run`. A single worker owns the model. A concurrent run receives HTTP 409. Disconnects and `POST /cancel` with the run ID signal that worker.
2. `engine.py` owns separate histories and chooses each speaker. Only Jules receives a style override. Each round sends one prompt per active branch to the MLX batch generator. Responses can complete in any order. The next round waits for the batch, including one permitted retry for invalid structure.
3. `local_model.py` limits each prompt to 4,096 tokens. Replies have an 88-token cap, evaluations 320. The engine limits an experiment to 12 turns × 3 branches, plus three reviews, with at most two attempts per item. Batch and experiment deadlines are 45 and 180 seconds, checked between generation steps. Native calls cannot be interrupted mid-step.
4. A separate pass over each finished transcript receives the scenario and selected source messages, without style labels. Clarity uses the first reply, reciprocity the third turn when available, boundaries the first matching lexical cue or the midpoint, tension the final turn and tone the last Jules text. The engine binds and verifies source IDs itself. The browser takes quoted text from the transcript. These are reading prompts. The model can repeat itself, contradict details or misinterpret the text.
5. Metrics count prompt tokens and emitted non-stop tokens for every returned attempt. This includes constrained JSON syntax and malformed replies. A cancelled batch can have partially decoded tokens outside those totals. A generation count refers to individual prompt rows across batches.
6. Each finished branch receives a server-generated HMAC over its original run ID, branch number, validated setup and messages. The browser holds that value outside the export. `POST /fork` verifies it before accepting a cut point, copies only that prefix into a new run and sends the model only the selected branch. A server restart invalidates old proofs. Forks cannot be chained.
7. A malformed generation or exact copy of the prior message with at least five words gets one fresh attempt. Both attempts use constrained JSON decoding. A separate sampler for each active row emits the object syntax, preserving punctuation before closing quotes. The model generates the words and chooses the end flag. The usual strict parser runs afterward. Exhausted attempts remain visible as branch failures.

## Language and limits

The English presets share a single fictional baseline for Jules. In the default Reserved style the sampler uses the first standalone period or exclamation mark as a sentence boundary. A reply of more than eight whitespace-separated words or a question mark triggers a retry. Editing that style removes the length and question constraint. The comparison counts words separately with a Unicode pattern that keeps contractions together. Its numbers are descriptive. They do not measure warmth or compatibility.

The sampler masks decimal tokens, common unsupported day names and a small set of recurring props such as books or headphones when missing from the input for that row. Text checks reject unrelated preset names, unexpected speaker labels, selected unsupported family and job claims, calendar cues and some language switches. These checks are deliberately narrow. They can miss inventions, reject a valid reply or make the language feel clipped. Read the source messages before trusting any note.

## Scope and privacy

Use fictional details in all simulation fields. These simulated conversations cannot establish anyone's feelings or predict an outcome. There is no external messaging, account storage, transcript logging or tracking. Basic masking is incomplete. Keep sensitive data out of the setup. Reload discards the visible run. Explicitly saved JSON includes setup and generated transcripts.

Only the separate calibration field accepts permissioned excerpts. It measures text locally in the browser. The application never submits that input or its line measurements. Approved style phrases become part of the setup and can appear in exports. The consent box records no proof of permission. Browser extensions, clipboard history and keyboard services are outside the app’s control.

Keep this service on loopback. It has no user authentication or multi-tenant isolation. Hosting would require a separate service design, privacy review, authentication and resource controls. The tested deployment is a single Apple silicon Mac.

## Verification

```sh
python3 -m unittest discover -s tests -v
python3 -m venv .venv-qa
.venv-qa/bin/pip install playwright==1.66.0 ruff==0.17.7
.venv-qa/bin/ruff check .
.venv-qa/bin/ruff format --check .
node --check ui/app.js
node --test tests/calibrate.test.mjs
# With the local server running on 7385
.venv/bin/python tests/smoke.py
# With Chrome installed
.venv-qa/bin/python tests/personas.py /tmp/parallel-profiles
.venv-qa/bin/python tests/calibration.py /tmp/parallel-calibration
.venv-qa/bin/python tests/browser.py /tmp/parallel-screens
.venv-qa/bin/python tests/browser_forks.py
# For a normal-speed H.264 capture, install FFmpeg and the Playwright recorder
.venv-qa/bin/playwright install ffmpeg
.venv-qa/bin/python tests/walkthrough.py /tmp/parallel-demo
```

Set `PARALLEL_URL` to a different loopback origin if testing another port. The fork test refreshes the screenshots in docs by default. Set `PARALLEL_SCREENS` to redirect them to another folder. [Initial browser metrics](docs/chrome-results.txt). Unit tests use test doubles. Browser checks and recordings use actual inference. Generated text and timings vary. An early conversational close or invalid output can fail a full-length capture.

See [profile checks](docs/profile-results.txt) for the three-person suite. Earlier runs below use previous builds and are kept as historical evidence.

The [first fork test](docs/fork-results.txt) included a partial original. A separate eight-turn regression produced five of the intended fifteen observations. We kept the same single-retry budget and changed the format requested for that retry. After this change the [original-flow checks](docs/regression-results.txt) and [fork checks](docs/fork-regression.txt) completed on both viewports. These are single runs. Either attempt can still fail.

## Sources

[MLX LM](https://github.com/ml-explore/mlx-lm) supplies inference and batching. [MLX Community's 4-bit Qwen3-4B-Instruct-2507](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b) derives from [Qwen's original model](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) under Apache 2.0. The weights are downloaded separately and checked against the SHA-256 in `setup.sh`. See [portrait provenance](docs/portraits.md) for all three AI-generated fictional adults. Instrument Sans and Newsreader ship locally with their [Instrument Sans](ui/fonts/instrumentsans-OFL.txt) and [Newsreader](ui/fonts/newsreader-OFL.txt) licenses. See [AUTHORS](AUTHORS.md) and [LICENSE](LICENSE).
