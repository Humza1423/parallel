# Did the extra training help?

[Rayan Ali](https://github.com/rayanali2) and [Hamzah Ali](https://github.com/Humza1423)

A synthetic conversation has 100 daily sessions, each with one question and one reply. Ten question patterns cross ten locations. The places change and the answers deliberately repeat. The 200 messages enter through the Instagram JSON importer. All numbers below are measurements of a running local server with Qwen3-4B-Instruct-2507 on an Apple M5. They test the machinery and its tendency to memorize short phrases. Testing how well it models an actual person requires their permission, more diverse messages and independent human judgments.

## Four ways of predicting the next message

Parallel used 70 sessions to learn, 15 to measure validation loss and 15 as a reserved test pool. The evaluation took eight distinct contexts from that pool. For each, it generated two samples in each of four conditions. Model prompts and search examples excluded the target reply. A separate causal forward pass scored each held-out token given only the prompt and preceding tokens. Each mode scored the same 51 tokens once. Lower log loss means greater probability assigned to the observed text.

| Configuration | Bits per token ↓ | Mean absolute word count error ↓ | Question match | Copy flags |
| --- | ---: | ---: | ---: | ---: |
| Plain model | 13.891 | 21.63 | 31% | 0 / 16 |
| Writing profile | 12.894 | 12.13 | 25% | 0 / 16 |
| Profile and prior examples | 3.661 | 2.50 | 50% | 0 / 16 |
| Same prompt with trained adapter | 0.879 | 1.44 | 88% | 3 / 16 |

The adapter had 655,360 trainable parameters. Seventy optimizer updates used 425 supervised tokens in 213.05 seconds. The 64 generations and scoring took another 273.02 seconds under shared load. Treat times as observations for that run.

The adapter assigned much greater probability to the targets. It also copied three earlier messages by the benchmark's lexical rule. That regression alone disqualifies it from activation. The benchmark retains raw draws so this behavior remains measurable. Interactive generation now rejects normalized whole-message matches of four or more words and eight-word excerpts, checks across bubble boundaries, and retries the affected lane without retrieved examples. Rephrasing, short common replies and invented details can still slip through.

## What the test can establish

The [measured adapter run](training-run.json) includes a paired bootstrap interval for each difference from the plain model. It resamples situations, never individual tokens or repeated generations. Eight correlated, templated situations give very limited evidence. The source templates repeat across splits even though sessions and full incoming contexts are distinct.

An independent [run without training](backtest-run.json) checked three situations and 18 samples. The 90.41-second run also verified that the server rejected training without separate consent. After recording the pre-vote aggregates, the test driver submitted ties to exercise review persistence, rejected activation and deleted the import. These were automated checks. There was no human preference study.

## Reproduce

Start a disposable server in the repository and leave it running.

```sh
.venv/bin/python server.py --port 7391 --ephemeral
```

Run each check from a second terminal. The [test driver](../../tests/live_backtest.py) refuses a persistent server or a preexisting import.

```sh
.venv/bin/python tests/live_backtest.py --train --limit 8 --repeats 2
.venv/bin/python tests/live_backtest.py --limit 3 --repeats 2
PYTHONPATH=. .venv/bin/python tests/live_studio.py
(cd web && ../.venv/bin/python tests/live_review.py)
```

Sampling and timings may vary. [Local training and validation](../training.md) covers the objective, bootstrap and promotion criteria.
