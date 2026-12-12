import {
  active,
  type Conversation,
  type Job,
  type JobReport,
  type Speaker,
} from "./model";
import { stages } from "./bench";

// The local trainer requires 100 reply transitions from three whole sessions.
// The server rechecks the split when creating each job.
const minimumReplies = 100;
const minimumVotes = 8;

export function isTraining(job: Job) {
  // An older saved adapter can predate the job kind discriminator.
  return job.kind === "training" || (job.kind == null && !!job.meta);
}

export function suggestedSpeaker(chat: Conversation): Speaker {
  return (
    chat.jobs?.find((j) => isTraining(j) && active(j.status))?.speaker ?? "self"
  );
}

export function readiness(stats: Conversation["backtests"], speaker: Speaker) {
  const counts = stats?.[speaker];
  if (!counts)
    return {
      blocked: false,
      message: "Training requires 100 replies across at least three sessions.",
    };
  if (counts.replies < minimumReplies || !counts.eligible) {
    return {
      blocked: true,
      message:
        "Training needs 100 replies across at least three sessions. This voice has " +
        counts.replies +
        " replies in " +
        counts.sessions +
        " sessions.",
    };
  }
  if (counts.test_sessions != null && counts.test_sessions < minimumVotes) {
    return {
      blocked: false,
      message:
        "Training is available. Activation needs eight distinct test sessions. This history has " +
        counts.test_sessions +
        ".",
    };
  }
  return {
    blocked: false,
    message:
      "Activation requires a blind review of at least eight distinct test sessions and a copying check.",
  };
}

export function canPromote(report?: JobReport) {
  const total = report?.total ?? 0;
  return (
    report?.promote === true &&
    report.judged === total &&
    total >= Math.max(minimumVotes, report.required ?? 0) &&
    report.candidate === "adapter" &&
    report.baseline === "retrieval"
  );
}

export function adapterScores(report?: JobReport) {
  if (
    !report?.total ||
    report.judged !== report.total ||
    report.candidate !== "adapter" ||
    report.baseline !== "retrieval"
  )
    return null;
  const memory = report.modes?.retrieval;
  const adapter = report.modes?.adapter;
  if (
    !adapter ||
    !memory ||
    !adapter.scored_tokens ||
    adapter.scored_tokens !== memory.scored_tokens ||
    adapter.scored_situations !== report.total ||
    adapter.scored_situations !== memory.scored_situations ||
    adapter.bits_per_token == null ||
    memory.bits_per_token == null ||
    !Number.isFinite(adapter.bits_per_token) ||
    !Number.isFinite(memory.bits_per_token)
  )
    return null;
  // The API's delta_bits is against the plain model. This comparison uses
  // retrieval as its baseline, with the same held-out tokens on both sides.
  return {
    baseline: memory.bits_per_token,
    trained: adapter.bits_per_token,
    delta: adapter.bits_per_token - memory.bits_per_token,
    tokens: adapter.scored_tokens,
    situations: adapter.scored_situations,
    truncated: adapter.truncated_replies ?? 0,
  };
}

export function validationScores(meta?: Job["meta"]) {
  if (
    meta?.base_loss == null ||
    meta.validation_loss == null ||
    !Number.isFinite(meta.base_loss) ||
    !Number.isFinite(meta.validation_loss)
  )
    return null;
  // Training cross-entropy is in natural log units per supervised token.
  return {
    baseline: meta.base_loss / Math.LN2,
    trained: meta.validation_loss / Math.LN2,
  };
}

const trainingStages: Record<string, string> = {
  ...stages,
  loading: "Loading weights",
  baseline: "Plain model validation",
  training: "Training",
  validation: "Adapter validation",
  adapter: "Memory + adapter",
};
export function progressText(job: Job) {
  const { stage = "", step, total } = job.progress ?? {};
  if (job.status === "queued") return "Queued";
  const count = total && step != null ? " · " + step + " / " + total : "";
  return (
    (trainingStages[stage] ?? (job.meta ? "Evaluating" : "Training")) + count
  );
}

export function trainingRoute(path: string, ids: string[]) {
  const [prefix, id, speaker] = path.split("/");
  if (
    prefix !== "#training" ||
    !ids.includes(id) ||
    !(speaker === "partner" || speaker === "self")
  )
    return null;
  return { id, speaker } as const;
}
