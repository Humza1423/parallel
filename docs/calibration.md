# Bring a writing pattern into a fictional exchange

[Rayan Ali](https://github.com/rayanali2) and [Hamzah Ali](https://github.com/Humza1423)

The first screen still starts a fictional run directly. Inside **Edit setup**, choose **Calibrate writing style**. This separate tool counts words and questions in the browser. A fixed set of phrases lets you try a pattern in a fictional exchange without copying anyone’s words.

![Style review on desktop. The reader has selected two editable style suggestions.](calibration.png)

## Try it with fictional text

Confirm that the example is fictional or that both participants gave informed permission. The app cannot verify permission. Choose **Try fictional text** or paste an excerpt in this format.

```text
Me: Should we take the long way?
Partner: Yes, please.
Me: Great.
  One more song?
Partner: You choose.
```

- Start each message with exactly `Me:` or `Partner:` and a space. Use the first label for your lines. Two leading spaces or a tab continue the preceding message. A blank line ends a message. Source line numbers start at one.
- Include at least two messages from each side. Limits are 100 messages, 160 lines, 600 characters per message and 12,000 characters in total. The browser measures length in UTF-16 code units. Long pastes over the total limit are cleared. Fix other rejected input in place or close to discard it.
- Remove personal information first. Only plain text is supported. There is no file reader, account connection or automatic message access.

Select **Review & clear text**. The textarea is emptied and replaced. Expand **See source lines** for the original line ranges, speaker labels, word counts and question indicators. There are no quotes, names or topic summaries in the review.

![Per-message numeric evidence with a multiline message covering lines three and four](calibration-lines.png)

## Read and change the suggestions

The [analyzer](../ui/calibrate.mjs) counts runs of Unicode letters and digits, keeping contractions and hyphenated words together. It ignores likely links, phone numbers and email addresses or handles. This is approximate. It can miss an identifier or count a name as a word. A message with at least one question mark counts once, even if it contains several questions.

| Measure | Default suggestion |
|---|---|
| Mean length up to five words | Brief |
| More than five through twelve | Medium |
| More than twelve | Longer |
| No messages with a question mark | Rarely |
| Some, but fewer than half | Sometimes |
| At least half | Often |

These thresholds are editing shortcuts. A small excerpt can be misleading. The tool does not infer personality, intent, preferences or relationships.

Change the menus to override a suggestion. Check either side or both and choose **Use selected styles**. The Me setting replaces Warm for Jules. The Partner setting appends a style to the current fictional partner’s editable profile, shared across all three branches. The two other styles, profiles’ names and scenario stay unchanged. Review the fields and choose **Apply setup**. Closing the setup without applying discards these edits.

[Phone review](calibration-mobile.png) · [Run the project](../README.md)

## What crosses the boundary

The parser returns numeric records and question flags. The suggestions come from fixed menus. The original excerpt and line evidence never enter the server’s run schema or the generated transcript. Cancelling, withdrawing permission or leaving the page clears the active sample. Closing calibration clears the review. The app creates no cookies, browser storage, telemetry or server logs for calibration. This is an application behavior, with no claim of secure memory erasure. Browser extensions, the system keyboard and clipboard history are outside this guarantee.

After explicit approval, style wording becomes editable setup text. The local model receives that setup when you run a simulation. Exports of a run or fork include its fictional setup and generated dialogue. Never paste private text into the regular setup fields.

## Verify

Run `node --test tests/calibrate.test.mjs` and `python -m unittest discover -s tests`. With the [browser prerequisites](../README.md) and server running, use `.venv-qa/bin/python tests/calibration.py /tmp/parallel-calibration`. Set `PARALLEL_URL` to the loopback server address if using another port. The test uses fictional markers only. It checks requests, form edits, storage, cancellation of entry, line references, source clearing, signed fork continuity and both JSON exports.

In one early test a model response failed twice, leaving ten observations. After changing the frequent-question wording to ask about preferences, the next run completed all fifteen observations, with one invalid attempt. This small sample cannot establish a reliability gain. Generated dialogue can still repeat itself or assume details the scenario never supplied.
