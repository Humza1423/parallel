import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { AdapterSummary } from "../src/adapter";
import { Profiles } from "../src/profiles";
import { type Conversation, type Job, type JobReport } from "../src/model";
import {
  adapterScores,
  canPromote,
  isTraining,
  progressText,
  readiness,
  suggestedSpeaker,
  trainingRoute,
  validationScores,
} from "../src/training";
const base = { scored_tokens: 120, scored_situations: 8 };
const modes = {
  base: { ...base, bits_per_token: 6 },
  profile: { ...base, bits_per_token: 5 },
  retrieval: { ...base, bits_per_token: 3, delta_bits: -3 },
  adapter: { ...base, bits_per_token: 3.75, delta_bits: -2.25 },
};
const report: JobReport = {
  promote: false,
  reason: "Held back",
  total: 8,
  judged: 8,
  wins: 1,
  ties: 2,
  required: 8,
  baseline: "retrieval",
  candidate: "adapter",
  modes,
};
const meta = {
  train_count: 70,
  holdout_count: 15,
  steps: 70,
  base_loss: 4 * Math.LN2,
  validation_loss: 3.5 * Math.LN2,
};
const training: Job = {
  id: "one",
  kind: "training",
  active: false,
  speaker: "partner",
  status: "running",
  progress: { stage: "training", step: 5, total: 70 },
};
const profile = {
  summary: "fixture",
  stats: { messages: 50, sessions: 10 },
  observations: [],
};
const chat: Conversation = {
  id: "fixture",
  name: "Lou",
  fictional: true,
  last: "",
  timestamp: 1,
  count: 101,
  messages: [],
  trainingConsent: true,
  profiles: { self: profile, partner: profile },
  jobs: [{ ...training, kind: "backtest", speaker: "self" }, training],
};
function markup(value?: JobReport) {
  return renderToStaticMarkup(
    createElement(AdapterSummary, { meta, report: value }),
  );
}
test("trained test comparison uses retrieval, not the API delta against base", () => {
  assert.deepEqual(adapterScores(report), {
    baseline: 3,
    trained: 3.75,
    delta: 0.75,
    tokens: 120,
    situations: 8,
    truncated: 0,
  });
  const html = markup(report);
  assert.match(html, /Retrieval/);
  assert.match(html, /3\.750/);
  assert.match(html, /\+0\.750 bits per token vs retrieval/);
  assert.doesNotMatch(html, /-2\.250/);
});
test("validation losses convert from natural logs to bits", () => {
  assert.deepEqual(validationScores(meta), { baseline: 4, trained: 3.5 });
  assert.match(markup(report), /3\.500/);
  assert.equal(validationScores({ base_loss: 4 }), null);
});
test("pending blind review suppresses all paired score cues", () => {
  const pending = { ...report, judged: 3 };
  assert.equal(adapterScores(pending), null);
  assert.doesNotMatch(markup(pending), /3\.750|Retrieval|Votes ·/);
  assert.match(markup(pending), /3 of 8 blind/);
});
test("unpaired or older reports never invent metrics", () => {
  assert.equal(
    adapterScores({
      ...report,
      modes: { ...modes, adapter: { ...modes.adapter, scored_tokens: 5 } },
    }),
    null,
  );
  assert.equal(
    adapterScores({
      ...report,
      modes: { ...modes, adapter: { ...modes.adapter, scored_situations: 7 } },
    }),
    null,
  );
  assert.equal(
    adapterScores({
      ...report,
      modes: { ...modes, adapter: { ...modes.adapter, bits_per_token: NaN } },
    }),
    null,
  );
  assert.equal(adapterScores({ ...report, modes: {} }), null);
  assert.equal(
    adapterScores({ ...report, candidate: "retrieval", baseline: "base" }),
    null,
  );
});
test("activation needs a passing adapter report and enough completed blind votes", () => {
  const passing = { ...report, promote: true };
  assert.ok(canPromote(passing));
  for (const patch of [
    { judged: 7 },
    { total: 2, judged: 2 },
    { required: 10 },
    { candidate: "retrieval" },
    { promote: false },
  ]) {
    assert.ok(!canPromote({ ...passing, ...patch }));
  }
});
test("profiles exclude other job kinds while preserving legacy training metadata", () => {
  assert.ok(!isTraining({ ...training, kind: "backtest", meta }));
  assert.ok(!isTraining({ ...training, kind: "unknown", meta }));
  assert.ok(isTraining({ ...training, kind: undefined, meta }));
  assert.equal(suggestedSpeaker(chat), "partner");
  assert.equal(progressText(training), "Training · 5 / 70");
  assert.equal(progressText({ ...training, status: "queued" }), "Queued");
});
test("training route restores the correct conversation and voice only", () => {
  assert.deepEqual(trainingRoute("#training/fixture/partner", ["fixture"]), {
    id: "fixture",
    speaker: "partner",
  });
  assert.equal(trainingRoute("#training/deleted/self", ["fixture"]), null);
  assert.equal(trainingRoute("#training/fixture/other", ["fixture"]), null);
  assert.equal(trainingRoute("#backtest/fixture/self", ["fixture"]), null);
});
test("restored profiles render active progress and never offer adapter actions for a backtest", () => {
  const props = {
    chat,
    setTrainingSpeaker: () => {},
    close: () => {},
    refresh: async () => {},
    deleted: () => {},
  };
  const html = renderToStaticMarkup(
    createElement(Profiles, { ...props, trainingSpeaker: "partner" }),
  );
  assert.match(html, /Training · 5 \/ 70/);
  assert.match(html, /Stop training/);
  assert.match(html, /training-panel" open/);
  const self = renderToStaticMarkup(
    createElement(Profiles, { ...props, trainingSpeaker: "self" }),
  );
  assert.doesNotMatch(self, /Stop training|Stop evaluation|Blind review/);
});
test("training cutoff differs from activation readiness", () => {
  const small = { sessions: 3, replies: 99, eligible: true, test_sessions: 1 };
  const enough = { ...small, replies: 100 };
  const stats = { self: small, partner: enough };
  assert.equal(readiness(stats, "self").blocked, true);
  assert.equal(readiness(stats, "partner").blocked, false);
  assert.match(readiness(stats, "partner").message, /Activation needs eight/);
});
