# Review Parallel Studio

[Rayan Ali](https://github.com/rayanali2) · [Hamzah Ali](https://github.com/Humza1423)

## What changed

A fictional preset and a pair of text counters used to drive the experience. The new app starts from an actual conversation timeline, calculates speaker-specific patterns, retrieves relevant earlier replies and runs three separate simulations. The existing launcher still opens the app at port 7388.

The new FastAPI service replaces the demonstration HTTP bridge. The React workspace replaces the old static page. The original engine modules remain available for regression tests. The service has no route for contacting Instagram or sending messages. The only persistent database lives outside the checkout and uses a per-installation key.

## How to review

The review branch is based on the previous local main, `38e52bb`. To inspect the standalone review bundle in a new directory, run the commands below from its containing folder.

```sh
git clone -b overnight/parallel-studio Parallel-Studio.bundle Parallel-review
cd Parallel-review
git diff --stat 38e52bb HEAD
./setup.sh
.venv/bin/python server.py --ephemeral --port 7391
```

Open [the disposable instance](http://127.0.0.1:7391). If a remote becomes available, verify the base is present before publishing the feature branch. Never push directly to its default branch. This bundle contains source and fictional examples. Dependencies and model weights download separately.

## What to check

The [test record](studio/verification.md) includes an interactive checklist, browser recording, timings, limitations and measurement instructions. The main risk is the gap between surface fluency and conversational accuracy. Keep a trained adapter inactive until the review gate passes. Recheck permission and retention on any real conversation. No public deployment is included.

[Desktop](studio/workspace.png) · [Phone](studio/mobile.png) · [Conversation](studio/conversation.png) · [Memory inspection](studio/memory.png) · [Training details](training.md)
