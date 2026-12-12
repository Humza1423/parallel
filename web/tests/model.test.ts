import { test } from "node:test";
import assert from "node:assert/strict";
import {
  startInput,
  selectAnchor,
  evidence,
  visibleTurns,
  messageEnd,
  type Branch,
  type Run,
  active,
  chatUrl,
} from "../src/model";
const input = {
  conversationId: "maya",
  anchorId: "b",
  topic: "  weekend walk ",
  draft: "",
  turns: 12,
  styles: ["Calm", "Bright", "Direct"],
};
const branch: Branch = {
  status: "completed",
  messages: [
    { id: "a", turn: 1, speaker: "self", text: "One" },
    { id: "b", turn: 2, speaker: "partner", text: "Two" },
  ],
};
test("choose newest by default or preserve an earlier starting point", () => {
  assert.equal(selectAnchor(branch.messages)?.id, "b");
  assert.equal(selectAnchor(branch.messages, "a")?.id, "a");
  assert.equal(selectAnchor(branch.messages, "removed")?.id, "b");
  assert.equal(selectAnchor([]), undefined);
});
test("keep exact multiline draft and new topic", () => {
  const draft = "  what about tonight?\nlet’s walk  ";
  const value = startInput({ ...input, draft });
  assert.equal(value.draft, draft);
  assert.equal(value.topic, "weekend walk");
  assert.equal(startInput({ ...input, draft: "   " }).draft, "");
});
test("require three personalities and a conversation", () => {
  for (const styles of [
    [],
    ["One", "Two"],
    ["A", "B", "  "],
    ["A", "B", "C", "D"],
  ])
    assert.throws(() => startInput({ ...input, styles }));
  assert.throws(() => startInput({ ...input, anchorId: "" }));
});
test("per-lane budgets reject fractional and out-of-range values", () => {
  for (const turns of [-1, 1, 4.4, 41, NaN])
    assert.throws(() => startInput({ ...input, turns }));
  for (const turns of [2, 12, 40])
    assert.equal(startInput({ ...input, turns }).turns, turns);
});
test("scrubbing returns prefixes without modifying originals", () => {
  assert.equal(visibleTurns(branch, 0).length, 0);
  assert.equal(visibleTurns(branch, 1).length, 1);
  assert.equal(visibleTurns(branch, null).length, 2);
  const run = {
    ...input,
    id: "r",
    status: "completed",
    comparison: [],
    branches: [branch, { status: "completed", messages: [] }],
  } satisfies Run;
  assert.equal(messageEnd(run), 2);
});
test("quotes resolve only inside the selected lane", () => {
  assert.deepEqual(
    evidence(branch, ["b", "missing", "a"]).map((m) => m.text),
    ["Two", "One"],
  );
});
test("stopped runs are terminal", () => {
  assert.ok(active("running") && active("queued"));
  for (const status of ["failed", "cancelled", "completed"])
    assert.ok(!active(status));
});
test("conversation keys use one path component", () => {
  assert.equal(chatUrl("id/a"), "/api/conversations/id%2Fa");
});
import { forkPoints, turnGroups, forkStart } from "../src/model";
test("multiple bubbles count as one turn and one available fork point", () => {
  const repeated = {
    ...branch,
    messages: [
      branch.messages[0],
      { ...branch.messages[0], id: "a2", text: "again" },
      branch.messages[1],
    ],
  };
  assert.deepEqual(
    forkPoints(repeated).map((row) => row.turn),
    [1, 2],
  );
  assert.equal(turnGroups(repeated)[0].text, "One\nagain");
  assert.equal(forkStart(repeated, 2), 2);
  assert.equal(forkStart(repeated, 0), 0);
  assert.equal(forkStart(repeated, 39), 2);
});
test("forty is terminal and cannot start a fork", () => {
  const full = {
    ...branch,
    messages: Array.from({ length: 40 }, (_, i) => ({
      ...branch.messages[i % 2],
      id: String(i),
      turn: i + 1,
    })),
  };
  assert.equal(forkPoints(full).length, 39);
  assert.equal(forkStart(full, null), 38);
  assert.equal(forkStart(full, 40), 39);
});

import { pack, unpack } from "../src/voice";
test("agent preferences and multiline examples survive editing", () => {
  const spec = {
    description: "Low key — don't rush",
    scales: [1, 4, 2, 3, 0, 2],
    examples: "sure!\nwhat time?",
  };
  assert.deepEqual(unpack(pack(spec)), spec);
  assert.equal(pack(unpack("My original style")), "My original style");
});
