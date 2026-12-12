# When all fifteen citations pointed to the first message

**[Rayan Ali](https://github.com/rayanali2) and [Hamzah Ali](https://github.com/Humza1423)** · Parallel · Built with Codex

![Three generated exchanges paused on the third turn](hero.png)

The question was simple. If Sam asks whether Saturday still works, what happens when Jules replies three different ways? Each version of Jules gets a different style. The copies of Sam start with the same profile. Both characters keep talking. At any point you can read across the columns to see how the conversation has changed.

The difficult part was making the comparison easy to question. In one early run, our model returned five observations for each of three conversations. Every observation had a valid source ID. All fifteen pointed to the first reply, even when a note described a later message about bringing a book.

![Earlier build with every link leading to the first turn](before.png)

## What runs together

One Apple silicon Mac loads a single copy of [Qwen3 4B Instruct](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) through MLX LM. The Python engine holds three lists, each initialized with the same fictional opening. To decide who speaks, count the messages, including Sam's opening.

```python
is_user = len(history) % 2 == 1
who = "Jules" if is_user else "Sam"
data.update(speaker=who, profile=cfg["user" if is_user else "partner"])
if is_user:
    data.update(style=cfg["styles"][branch])
```

That last condition matters. Telling Sam that Jules is trying to be assertive would give Sam information only the experimenter has. Instead, Sam gets the scenario, a fixed profile and the visible texts in that branch. The evaluator also receives no style label.

Each round feeds up to three prompts to the batch generator. The first reply to finish appears as soon as its JSON passes validation. The next round waits for outstanding replies and a possible retry. This design keeps the columns roughly aligned at the cost of making faster conversations wait for the slowest. A single worker owns the model and checks cancellation between decoding steps.

## Moving the choice of evidence

In the first version, the evaluation prompt showed a sample response with a literal 1 in each citation field. We saw the model reproduce that pattern. Syntax checks could catch a reference to a nonexistent turn, but they could never tell us whether a real turn was relevant.

Our next version selected a source message for each dimension ahead of time. Clarity starts with the first proposal. Reciprocity uses Jules's first opportunity to answer Sam's response, usually turn three. A small list of words such as “prefer” and “instead” selects a possible boundary, falling back to the midpoint. Tension looks at the close and tone at Jules's final text.

Initially, we required the evaluator to repeat those IDs exactly. A mobile test returned only ten of fifteen notes after one branch failed validation. The app preserved the conversations and showed a partial result. The final version asks for a short observation per key and handles the IDs entirely in Python. It checks that the selected object is the one at that position in the original transcript. The browser takes the excerpt directly from the message.

![The updated review pairs each observation with its source text](hero-notes.png)

This still leaves plenty of room for misinterpretation. A quiet walk can be a casual suggestion. It needn't be a personal boundary. In the screenshot, a model note describes a request for a journal even though the quoted text offers to bring one. Selecting the note opens the exact turn so a reader can check the interpretation. That is the useful part of the design.

## Try the comparison

On an Apple silicon Mac, run `./setup.sh` and `.venv/bin/python server.py`. Open http://127.0.0.1:7385, start the simulation and drag the slider back to turn three. Choose **Compare**, then select a reciprocity note. Change the opening and run again.

The screenshot run made 28 generations for 24 replies, three reviews and one invalid response. The first reply appeared after 1.64 seconds of engine time. The entire run took 26.031 seconds on an Apple M5. Those numbers describe a single local run. Sampling, text length and other activity on the machine all affect them.

The exercise is a way to read generated dialogue critically. A single model plays every participant and judges its own writing. It can repeat details, invent them or overlook a change of plan. The product uses fictional profiles, sends no messages and makes no prediction about real people.

## Revisiting one decision

![Two continuations after turn two](cookies-example.png)

A fork asks a smaller question. What would happen if Jules changed style after the second message, keeping everything up to that point? Re-running the original experiment would sample a new opening exchange and change the context. A fork instead sends a signed record of the completed original back to the local process.

When a branch reaches its cap or closes naturally, the server computes an HMAC over its experiment ID, branch index, configuration and messages. The key exists only for that process. To start a fork, the server verifies the record, copies the requested prefix, and uses the same speaker rule as before. The model never receives the discarded suffix. This keeps the server from needing a history database. It also means a restart invalidates the proof, and the only way to create a new proof is to generate another original.

If the original cap was four and we keep two messages, that leaves two new turns plus one assessment. Allowing one retry per generation gives a hard limit of six model requests. The user can inspect the results side by side, moving the replay slider as often as they like without another call.

In the desktop capture, Jules's original message proposes a walk in the park. In the alternative, the message offers cinnamon sugar cookies. Sam then mentions cookies as well. Those are direct observations about this generated pair. A style change and sampling variation can both affect the outcome. The comparison labels exact text differences and leaves interpretation to the reader.
