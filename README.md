# Parallel

**[Rayan Ali](https://github.com/rayanali2) · [Hamzah Ali](https://github.com/Humza1423)**

What changes when you say the same thing three different ways? Choose a moment in a conversation and watch three versions of your texting style play through it. Every lane has its own copy of a simulated conversation partner. Everything stays in Parallel.

![Conversation and three editable voices](docs/studio/workspace.png)

[Watch the 35-second demo with inference waits sped up](docs/studio/review.mp4) · [Measured training results](docs/studio/held-out.md) · [Verification](docs/studio/verification.md)

## Start on Apple silicon

Use Python 3.12, Node 20 or later, npm, and a Mac account with an unlocked login Keychain. The setup downloads public model files and dependencies. The 4-bit Qwen checkpoint is 2.26 GB. Inference runs locally with MLX.

```sh
./setup.sh
.venv/bin/python server.py
```

Open [Parallel](http://127.0.0.1:7388) or double-click **Open Parallel.command**. Leave the server running. For a disposable session use `--ephemeral --port 7391`. Run only one persistent process per Mac account.

### Try it

Choose Maya, Tess or Nina. Their source histories are fictional. Press **Run three ways** for real generation on both sides. Each lane can finish early. Tap a lane heading to inspect which historical exchanges were retrieved for each turn. Use **Compare** to jump to the evidence in a transcript. The fork icon keeps the original and changes one lane from a turn you select.

- **Reply** starts after the selected message. Click any earlier message to change the cutoff. A starting point on your own message generates a follow-up.
- **New topic** lets you introduce a situation. Only your side sees that instruction.
- Leave the draft empty for three independent openers. If you write a draft, the first lane uses your wording exactly and continues in your usual style.
- Click a personality to edit its description, adjust six aspects of voice or add examples. The controls change generation instructions. To change model weights, use the separate training flow.
- A turn can contain several bubbles. The slider moves through turns. Refresh the browser to reconnect. A server restart preserves partial transcripts and marks interrupted jobs failed.

[Workspace](docs/studio/workspace.png) · [Mobile](docs/studio/mobile.png) · [Source inspection](docs/studio/memory.png) · [Comparison](docs/studio/compare.png)

## Use an Instagram export

1. Obtain informed permission from both participants. In Meta Accounts Center, select your Instagram profile under **Your information and permissions → Export your information**. Choose a device export, messages, JSON and the desired date range.
2. Open **Import chat**. Choose the ZIP or a single conversation JSON. For large downloads, make a smaller ZIP with just the desired thread’s message JSON pages. The parser accepts up to 32 MiB compressed, 64 MiB expanded JSON, 256 JSON pages and 100,000 messages. Media files stay unopened.
3. Select one two-person conversation, confirm which participant is you, and remove anything you want excluded before saving. Uploading another export updates matching message IDs. Missing messages in a later export aren't interpreted as deletions. A changed thread identity can appear separately.
4. Open **Profiles** to see both speakers’ writing patterns, inspect the cited sources, add corrections or remove messages. Excluding an imported message invalidates associated runs and training artifacts. Corrections apply to the latest snapshot. Earlier cutoffs exclude later corrections and trained adapters.

No Instagram password, API key, live messaging permissions or scraping. The preview parses the archive on the local server and keeps candidates in memory for up to ten minutes. Only the chosen thread is saved. Closing the preview releases it. App permission records are self-attested. Never upload a real export to an issue, commit, demo or chat.

## What the agents learn

The history engine measures each speaker’s style and constructs a timeline of incoming contexts paired with their actual replies. At each turn, the engine looks for similar **incoming situations** using keyword matches and a local multilingual E5 encoder. It blends nearby response patterns with the speaker's overall habits, so a few examples don't dominate. The generator sees the most recent dialogue and a small sample of past responses. A retrieved exchange is evidence about the model input. It cannot prove why a sentence was generated.

Private agent histories are independent. A turn in one lane never becomes another lane's input. Simulated messages never train the models. Comparisons use transcript measurements and cited phrases. They describe generated interactions and cannot tell you what someone actually feels or will do. The model can repeat itself, miss context or invent details.

## Test it against history

Select **Backtest** in the conversation header, choose either speaker, then **Start backtest**. Maya, Tess and Nina have short fictional histories. For imported chats, use a speaker with replies in at least three sessions separated by gaps of six hours or more. Training permission is separate.

Parallel splits the conversation chronologically. The earliest sessions supply the writing profile and search index. The model sees only the lead-in to each test reply. It generates several alternatives, and you compare a pair without knowing which system wrote which. You can close the tab and return to the same test. After the votes, compare log loss, length, wording, punctuation and copying. A lower loss means the observed messages were more probable under the model. This tells you nothing certain about the person's next decision.

![Review two anonymous replies](docs/studio/blind.png)

[How scoring works](docs/studio/held-out.md) · [Results](docs/studio/backtest.png) · [Phone](docs/studio/mobile-result.png)

## Train and evaluate

In **Profiles → Local training**, record separate permission from both people, save and select the target speaker. At least 100 usable reply turns from that speaker across three sessions are required. An adapter changes only a small set of weights, learned by predicting the target speaker's text from earlier turns. Training competes with generation for the same GPU, so jobs run one at a time.

Use **Evaluate** to compare the base model, profile, retrieval and adapter. The default covers up to eight situations with two samples per mode, or 64 generations. Blind review compares the personalized baseline with the adapter. At least eight independent test situations, a lower 95% Wilson bound above 50% for wins and no increase in measured copying are required before you can activate. You can roll back. A short history can support retrieval without qualifying for training. [Training internals, commands and measured limitations](docs/training.md).

## Data and access

The service binds to loopback. It trusts the local Mac account. On a shared or untrusted machine use a separate macOS account. Saved conversations, model adapters, reviews and run snapshots are stored in a SQLCipher database under `~/Library/Application Support/Parallel Studio`. The database key lives in macOS Keychain. Never delete the Keychain item while you still need the data. Use **Profiles → Delete** to remove a saved import and related records. Original exports, browser history, backups, OS snapshots and clipboard contents remain outside that operation. Independently saved personality text is global, so keep identifying details out of it.

[Private phone access](docs/access.md) uses Tailscale Serve and requires an awake Mac. Avoid exposing the local service directly to the Internet.

## Verify

```sh
.venv/bin/python -m pytest -q
(cd web && npm test && npm run build)
.venv/bin/python server.py --ephemeral --port 7391
# in a second terminal from the repo root
.venv/bin/python tests/live_backtest.py --limit 3 --repeats 2
PYTHONPATH=. .venv/bin/python tests/live_studio.py
(cd web && ../.venv/bin/python tests/imports.py)
(cd web && ../.venv/bin/python tests/live_review.py)
```

Browser checks require Chrome. The live checks use real MLX inference. Timing and wording vary with workload and sampling. The earlier fictional prototype remains in Git history and the older regression modules. Its screenshots and performance numbers describe that earlier version.

[Implementation notes](PLAN.md) · [Team](AUTHORS.md) · [Portrait provenance](docs/portraits.md)
