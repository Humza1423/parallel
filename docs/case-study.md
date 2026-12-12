# Why fifteen valid citations sent us to the wrong message

[Rayan Ali](https://github.com/rayanali2) and [Hamzah Ali](https://github.com/Humza1423) · Parallel · Built with Codex

![Three versions of Jules reply to one opening in Parallel](hero.png)

Maya asks if Saturday still works. Three versions of Jules answer her independently. Each copy of Maya reads only its own conversation. Give it a few more turns and it can be hard to tell how much the opening reply mattered.

We wanted a reader to be able to question the comparison. In one early run, the model returned five observations for each conversation. All fifteen source IDs existed. All fifteen led to the very first reply, even when the comment referred to a detail several turns later.

## Separate what each participant can see

An Apple silicon Mac loads one copy of [Qwen3 4B Instruct](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) through MLX LM. A local Python worker owns the model. The engine holds three histories, each beginning with the selected partner’s opening. Counting that opening, an odd number of messages means Jules speaks next.

```python
is_user = len(history) % 2 == 1
who = "Jules" if is_user else cfg["name"]
data.update(speaker=who, profile=cfg["user" if is_user else "partner"])
if is_user:
    data.update(style=cfg["styles"][branch])
```

That last condition matters. If the prompt told Maya that Jules was trying to sound reserved, she would have information only the experimenter has. The partner gets a fixed profile, the scenario and the visible history in that branch. The evaluator gets the transcript without a style label. Maya, Tess and Nina also have separate editable drafts in the browser.

Up to three prompts enter a generation batch together. A reply becomes visible as soon as it passes validation. The next round waits for outstanding replies and any permitted retry. That keeps the columns roughly aligned, at the cost of a slower branch holding up the other two.

## Put the quote next to the claim

The original prompt contained a literal 1 in every example citation. The model reproduced the pattern. Requiring a valid source ID gave us no way to know whether it had chosen a relevant line.

Now Python selects a message for each comparison before requesting a comment. Clarity uses the first reply. Reciprocity uses the third turn when available. A small list of words such as “prefer” and “instead” selects a possible boundary. The fallback is the midpoint. Tension looks at the last turn and tone at Jules’s final text.

![A comparison shows the model’s reading and the quoted source](hero-notes.png)

The server checks that the selected message occupies its stated position in the original list. The browser reads the quote from that list. Select the note to see it in context. In the screenshot the Warm branch asks “Do you want something else too?” The evaluator describes it as an open-ended inquiry. A person could answer with a simple yes or no. The source link makes it possible to disagree.

We also count words and question marks in Jules’s replies directly. A reader can check those observations without relying on a language model. Consecutive question marks count once. In this Maya recording, Jules averaged 11 words in Warm, 4 in Reserved and 6 in Direct. Only Warm asked questions. In Direct the model refers to “the usual spot” despite the setup mentioning just one earlier coffee. Even a completed run can contain details the prompt never established. These are descriptions of the text, with no score for whether a conversation went well.

## Keep the model in charge of the words

Switching to three partner profiles exposed a second problem. With a fixed JSON opening, Qwen could still leave off the end flag. In one test it emitted five separate JSON objects for a review. They were individually readable, but our program expected one object with five keys.

The decoder now gives each active row its own state. When a token contains both a question mark and a closing quote, it keeps the question mark and advances to the next field. The decoder supplies the JSON punctuation and key names. For a message’s end flag, it compares the model’s next-token scores for true and false. The model generates the words of every message and observation.

The parser still checks the final object. One fresh attempt is allowed. A second failure leaves a visible partial result. The browser suite caught another issue even after a full set of citations arrived. A reply had switched languages mid-sentence. We added a narrow check for that case. Other checks catch some unsupported dates, exact times and profile mix-ups. They cannot verify every claim in free text.

In the first three-profile browser test we got 15 notes for Maya, 10 for Tess and 10 for Nina. A later four-turn run produced 15 for each in Chrome, with no rejected attempts. The [test record](profile-results.txt) identifies the builds and includes the failures. Even the complete run had rough edges. In the Reserved branch the model compressed a reply into “Coffee. Walk. Book.” The book had appeared without any support from the setup. We added a small vocabulary mask for recurrent props absent from a row’s prompt and a single-sentence boundary for Reserved. A new subject can still slip through. That’s one reason to keep the full transcript visible.

## Keep the beginning and try another ending

![A fork compares two continuations after a shared prefix](fork-desktop.png)

When a branch finishes, the server computes an HMAC over the experiment ID, branch, configuration and messages. To fork a conversation, the browser returns that signed record with a cut point and edited instructions. The server checks the proof and passes only the shared prefix into a fresh generation. The discarded suffix never reaches the new prompt. A restart invalidates previous proofs.

A four-turn original cut after turn two leaves two new messages and one assessment. With one retry per item, the maximum is six generations. Replay costs no additional generation calls. Sampling alone can change the ending, so the result cannot establish what caused a difference.

On an Apple silicon Mac, run `./setup.sh` followed by `.venv/bin/python server.py`. Open http://127.0.0.1:7385, choose a profile and press **Try three replies**. After completion, compare a note with its source. Rewind to the second turn and choose **Fork**. The [test record](profile-results.txt) includes partial runs and notes on the hardware.

One model plays every participant and reviews its own writing. A useful next test would give different readers the same excerpts and ask where the selected evidence fails to support the comment. Parallel uses fictional adult profiles and generated portraits. It sends no texts and predicts nothing about a real person.
