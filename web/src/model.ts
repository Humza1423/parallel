export type Speaker = "self" | "partner";
export type Line = {
  id: string;
  speaker: Speaker;
  text: string;
  timestamp?: number;
  turn?: number;
};
export type Contact = {
  id: string;
  name: string;
  portrait?: string;
  fictional: boolean;
  last: string;
  timestamp: number;
  count: number;
};
export type Status =
  | "queued"
  | "running"
  | "completed"
  | "cancelled"
  | "failed"
  | "interrupted";
export type Index = {
  conversations: Contact[];
  styles: string[];
  model: string;
  memory: string;
  runs: {
    id: string;
    conversationId: string;
    status: Status;
    created: number;
  }[];
  persistent: boolean;
};
export type Profile = {
  summary: string;
  stats: Record<string, unknown>;
  observations: { text: string; ids: string[] }[];
};
export type JobReport = {
  promote: boolean;
  reason: string;
  total?: number;
  judged?: number;
  wins?: number | null;
  ties?: number;
  required?: number;
  candidate?: string;
  baseline?: string;
  modes?: Partial<
    Record<
      "retrieval" | "adapter",
      {
        bits_per_token?: number;
        scored_tokens?: number;
        scored_situations?: number;
        truncated_replies?: number;
      }
    >
  >;
};
export type Job = {
  created?: number;
  kind?: string;
  id: string;
  report?: JobReport;
  status: Status;
  active: boolean;
  speaker: Speaker;
  progress?: { stage?: string; step?: number; total?: number; loss?: number };
  error?: string;
  meta?: {
    steps?: number;
    validation_loss?: number;
    validation_count?: number;
    base_loss?: number;
    train_count?: number;
    holdout_count?: number;
  };
};
export type Review = {
  pair: null | {
    id: string;
    context: { speaker: string; text: string }[];
    a: string;
    b: string;
  };
  report: JobReport;
};
export type Conversation = Contact & {
  messages: Line[];
  profiles: Record<Speaker, Profile>;
  trainingConsent: boolean;
  jobs?: Job[];
  backtests?: Record<
    Speaker,
    {
      eligible: boolean;
      sessions: number;
      replies: number;
      train_sessions?: number;
      validation_sessions?: number;
      test_sessions?: number;
    }
  >;
  corrections?: Record<Speaker, string>;
};
export type Thread = {
  key: string;
  name: string;
  participants: string[];
  count: number;
  first: number;
  last: number;
};
export type Preview = { key: string; threads: Thread[] };
export type Candidate = {
  id: string;
  sender: string;
  text: string;
  timestamp: number;
};
export type RunInput = {
  conversationId: string;
  anchorId: string;
  topic: string;
  draft: string;
  styles: string[];
  turns: number;
};
export type Branch = {
  status: string;
  messages: Line[];
  error?: string;
  evidence?: Record<number, { mode: string; examples: string[][] }>;
};
export type Run = RunInput & {
  id: string;
  status: Status;
  error?: string;
  branches: Branch[];
  comparison: { branch: number; text: string; ids: string[] }[];
  fork?: { parent: string; branch: number; through: number };
};
export const LANES = ["Nonchalant", "Kind & outgoing", "Direct"];
export const active = (status?: string) =>
  status === "queued" || status === "running";
export function when(n?: number, time = false) {
  if (!n || !Number.isFinite(n)) return "";
  return new Date(n).toLocaleString(
    undefined,
    time
      ? { hour: "numeric", minute: "2-digit" }
      : { month: "short", day: "numeric" },
  );
}
export function selectAnchor(messages: Line[], id?: string) {
  return messages.find((m) => m.id === id) ?? messages.at(-1);
}
export function startInput(input: RunInput) {
  if (!input.anchorId || !input.conversationId)
    throw Error("Choose a starting message.");
  if (!Number.isInteger(input.turns) || input.turns < 2 || input.turns > 40)
    throw Error("Choose 2 to 40 turns.");
  if (input.styles.length !== 3 || input.styles.some((s) => !s.trim()))
    throw Error("Complete all three personalities.");
  return {
    ...input,
    styles: input.styles.map((s) => s.trim()),
    topic: input.topic.trim(),
    draft: input.draft.trim() ? input.draft : "",
  };
}
export function visibleTurns(branch: Branch, through: number | null) {
  return through === null
    ? branch.messages
    : branch.messages.filter((m, i) => (m.turn ?? i + 1) <= through);
}
export function evidence(branch: Branch, ids: string[]) {
  return ids.flatMap((id) => branch.messages.filter((m) => m.id === id));
}
export function messageEnd(run: Run) {
  return Math.max(
    0,
    ...run.branches.flatMap((b) => b.messages.map((m, i) => m.turn ?? i + 1)),
  );
}
export function asError(e: unknown) {
  return e instanceof Error ? e.message : "Please try again.";
}
export const key = encodeURIComponent;
export const chatUrl = (id: string) => "/api/conversations/" + key(id);
export const runUrl = (id: string) => "/api/runs/" + key(id);
export const jobUrl = (id: string) => "/api/training/jobs/" + key(id);
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
  renew = true,
): Promise<T> {
  const upload = body instanceof FormData;
  const response = await fetch(path, {
    method,
    signal,
    cache: "no-store",
    credentials: "same-origin",
    ...(body === undefined
      ? {}
      : upload
        ? { body }
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
  });
  // A loopback server restart invalidates the session cookie. Only retry reads.
  if (
    response.status === 401 &&
    method === "GET" &&
    renew &&
    path !== "/api/state"
  ) {
    await api("/api/state", "GET", undefined, signal, false);
    return api<T>(path, "GET", undefined, signal, false);
  }
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      payload?.error ??
      payload?.detail ??
      (typeof payload === "string" ? payload : null);
    throw Error(
      typeof message === "string"
        ? message
        : response.status === 401
          ? "Session ended. Reload this tab."
          : "Request failed (" + response.status + ").",
    );
  }
  if (!payload && method === "GET")
    throw Error("No response from Parallel. Please retry.");
  return payload as T;
}
export function turnGroups(branch: Branch) {
  const groups: { turn: number; speaker: Speaker; text: string }[] = [];
  branch.messages.forEach((message, i) => {
    const turn = message.turn ?? i + 1;
    const last = groups.at(-1);
    if (last?.turn === turn) last.text += "\n" + message.text;
    else groups.push({ turn, speaker: message.speaker, text: message.text });
  });
  return groups;
}
export function forkPoints(branch: Branch) {
  return turnGroups(branch).filter((row) => row.turn < 40);
}
export function forkStart(branch: Branch, through: number | null) {
  const points = forkPoints(branch);
  const upper =
    through ?? Math.max(0, (turnGroups(branch).at(-1)?.turn ?? 0) - 2);
  return points.filter((p) => p.turn <= upper).at(-1)?.turn ?? 0;
}
