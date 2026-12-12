# Parallel studio verification

[Rayan Ali](https://github.com/rayanali2) · [Hamzah Ali](https://github.com/Humza1423)

Hardware was an Apple M5 Mac with 24 GiB unified memory. Checks used Python 3.12, MLX LM 0.32.2, React, Vite and Chrome. All inputs were fictional. The evidence covers data flow, model execution and isolation. No accuracy claim about a real person's responses follows from these tests.

| Check | Observed result |
| --- | --- |
| Python tests | 71 passed, plus 28 subtests |
| Web tests | 28 passed, including exact drafts, custom controls and multi-bubble forks |
| Production build | TypeScript and Vite passed. Both locally served fonts loaded in Chrome |
| Chrome import | Selected one synthetic ZIP, excluded a message, updated the same thread, corrected a profile and deleted it |
| Real MLX over HTTP | Two JSON pages produced 16 source messages. Draft plus two alternatives completed with 11 inference calls in 34.58 s |
| Fork | Preserved the prefix and both untouched lanes. Four calls in 9.56 s. Deletion removed the test import |
| Browser | Tested 1440 × 900 and 390 × 844, including theme, topic, custom voice, timeline, lane changes, profile controls and reconnect |
| Local storage | Encrypted database reopened with Keychain key, retained a fictional run, and returned the saved run by its URL |
| Remote gate | Simulated a tailnet request with correct, wrong and missing owner identity. No live phone or Tailscale test |
| QLoRA | [Measured synthetic backtest](held-out.md) with 70 optimizer steps and 64 generated replies. The copy check blocked eligibility. |

[Watch the backtest](review.mp4) · [Compare results](backtest.png). The browser checked the actual service response against the displayed bits per token, restored the ballot on reload and generated three independent lanes. It submitted an automated tie. Real people supplied no messages or votes. A source-copy retry fired once while recording. The final three branches completed in 70.48 seconds with 11 model calls. The recording accelerates the two inference waits by 16× and 10× respectively. Its one-session example scored 8.357 bits per token for the plain model and 8.994 with retrieval. This case favored the plain model.

Benchmark sampling deliberately shares a seed across configurations. A subsequent change isolates the sampler of each interactive run and fork from the last benchmark draw. The HTTP run and fork above used this final version and asserted distinct seeds, unchanged sibling lanes, and successful deletion.

## Previous capture

[Watch the browser run at 4× speed](walkthrough-4x.mp4). The recorded default simulation took 83.44 s under concurrent load, with 27 model calls, 13,684 input tokens and 233 output tokens. The screen capture also includes setup, comparison and retrieval inspection. This recording preceded the last change to stop after agreements. The first cold reply in this capture exceeded the five-second warm target. A warm first-reply performance guarantee has not been established.

During development a four-bit 8B candidate also generated a six-turn-capped example. That run took 55.4 s and invented some details. Comparisons under varying background load are not controlled speed measurements. The installed 4B model remains the default and the supported adapter base.

Earlier runs echoed frequent words and occasionally failed a lane after a repeated response or a closing token. The revised prompts use speaker-oriented chat roles and omit the list of frequent words. The engine recognizes a trailing end marker and surfaces a failed turn if both attempts are invalid. Repetition and unsupported details remain possible.

## Reproduce

Follow the [README commands](../../README.md). A separate smoke benchmark uses one unseen partner reply per fictional conversation, five draws per situation and three model configurations.

```sh
PYTHONPATH=. .venv/bin/python tests/voice_benchmark.py
```

The benchmark compares surface features of the actual withheld reply. Many different messages could be reasonable. Neither token overlap nor similar length establishes a faithful simulation. A real-world assessment needs permission from both participants, a larger set of independent situations, and blinded human review.

## Review checklist

- Try each fictional conversation before importing anything. Open the lane headings and check that citations belong to the selected thread.
- Select a much earlier message and verify later exchanges do not appear in retrieved examples.
- Type a multiline draft. Confirm only the first lane receives that exact draft. Switch to a new topic and change a voice.
- Refresh during generation, stop, fork and compare. Verify the original is intact and the other lanes are preserved.
- Import an authorized archive, exclude one message, reimport, revoke training consent and delete the conversation.
- On a test Mac with private access configured, verify the owner can reach the HTTPS page while a second identity receives a denial.

## Does learning the burst length help?

For each of three fictional histories we held out a later reply from the partner and generated five alternatives per model configuration. We repeated the same seeded experiment with a soft bias on the stop token. The bias uses the median and upper range of token counts from up to 128 earlier bursts by that speaker. It acts only when the model already considers ending plausible.

[Aggregate results by conversation](benchmark.json). Run the command above with and without the `--without-cadence` option to compare. Word error is the mean absolute difference from the target length. Question match compares the presence of a question mark. F1 measures overlap of word tokens with the single reference. The unpersonalized base is unchanged between trials.

| Method | Length error in words ↓ | Question match ↑ | Token F1 ↑ |
| --- | ---: | ---: | ---: |
| Base | 23.8 | 60.0% | 0.101 |
| Profile | 33.3 | 60.0% | 0.068 |
| Profile and retrieval | 20.3 | 46.7% | 0.100 |
| Profile with length bias | 18.0 | 60.0% | 0.091 |
| Profile and retrieval with length bias | 14.7 | 33.3% | 0.119 |

These 90 generations cover only **three distinct situations**. The individual samples are correlated. Read these numbers as a diagnostic of generation behavior. They do not establish whether the simulated voice would be familiar to the person whose messages supplied the history.

Compared with retrieval alone, the length bias reduced average absolute length error by 5.6 words. Matching the presence of a question mark fell from 46.7% to 33.3%. The length bias is enabled for speakers with at least three observed bursts. A good next test would ask both participants to judge voice and contextual appropriateness across unfamiliar, independent situations. The small fictional benchmark cannot answer that question.

The final HTTP regression with the length adjustment enabled completed all three branches in 34.39 seconds (11 calls), then completed the single-lane fork in 7.57 seconds (four calls). The test verified exact draft retention, unchanged peer lanes, preserved fork prefix and deletion. Differences in sampling, natural ending and machine load make the timings unsuitable for a speed comparison.
