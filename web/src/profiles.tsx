import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  CircleOff,
  Trash2,
  Undo2,
} from "lucide-react";
import {
  active,
  api,
  asError,
  chatUrl,
  jobUrl,
  when,
  type Conversation,
  type Speaker,
  type Job,
  type Review,
  type Line,
} from "./model";
import { Busy, ErrorLine, Modal } from "./ui";
import { Bubbles } from "./history";

import { AdapterSummary } from "./adapter";
import {
  canPromote,
  isTraining,
  progressText,
  readiness,
  suggestedSpeaker,
} from "./training";

type ProfileProps = {
  trainingSpeaker?: Speaker;
  setTrainingSpeaker: (speaker?: Speaker) => void;
  chat: Conversation;
  close: () => void;
  refresh: () => Promise<void>;
  deleted: () => void;
};
function statLabel(word: string) {
  return word
    .replace(/_/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .toLowerCase();
}
function metric(value: unknown) {
  if (typeof value === "number")
    return Number(value.toFixed(4)).toLocaleString(undefined, {
      maximumFractionDigits: 4,
    });
  return String(value);
}
export function Profiles({
  chat,
  close,
  refresh,
  deleted,
  trainingSpeaker,
  setTrainingSpeaker,
}: ProfileProps) {
  const [speaker, selectSpeaker] = useState<Speaker>(
    trainingSpeaker ?? suggestedSpeaker(chat),
  );
  const restored = useRef(!!trainingSpeaker);
  const trainingPanel = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (!restored.current) return;
    const id = requestAnimationFrame(() =>
      trainingPanel.current?.scrollIntoView({ block: "start" }),
    );
    return () => cancelAnimationFrame(id);
  }, []);
  const available = readiness(chat.backtests, speaker);
  const [corrections, setCorrections] = useState({
    self: chat.corrections?.self || "",
    partner: chat.corrections?.partner || "",
  });
  const [consent, setConsent] = useState(chat.trainingConsent);
  const [pending, setPending] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [excluded, setExcluded] = useState<string[]>([]);
  const [source, setSource] = useState<Line>();
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(40);
  const training = (chat.jobs ?? [])
    .filter((j) => isTraining(j) && j.speaker === speaker)
    .sort((a, b) => (b.created ?? 0) - (a.created ?? 0));
  const profile = chat.profiles[speaker];
  const dirty =
    consent !== chat.trainingConsent ||
    (["self", "partner"] as Speaker[]).some(
      (s) => corrections[s] !== (chat.corrections?.[s] || ""),
    ) ||
    excluded.length > 0;
  const url = chatUrl(chat.id);
  async function action(fn: () => Promise<void>) {
    setPending(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(asError(e));
    } finally {
      setPending(false);
    }
  }
  async function save() {
    await api(url, "PATCH", {
      corrections,
      trainingConsent: consent,
      ...(excluded.length ? { excluded } : {}),
    });
    if (excluded.length) setCorrections({ self: "", partner: "" });
    setExcluded([]);
    setSource(undefined);
    await refresh();
  }
  const matches = chat.messages.filter((m) =>
    m.text.toLocaleLowerCase().includes(search.toLocaleLowerCase()),
  );
  function exclude(id: string) {
    setExcluded(
      excluded.includes(id)
        ? excluded.filter((m) => m !== id)
        : [...excluded, id],
    );
  }
  if (confirmed)
    return (
      <Modal
        title="Delete this conversation?"
        lock={pending}
        onClose={() => setConfirmed(false)}
      >
        <p>
          Remove {chat.name}’s conversation, profiles and associated runs from
          Parallel. This cannot be undone.
        </p>
        <ErrorLine error={error} />
        <div className="actions">
          <button onClick={() => setConfirmed(false)} disabled={pending}>
            Keep it
          </button>
          <button
            className="danger"
            disabled={pending}
            onClick={() =>
              action(async () => {
                await api(url, "DELETE");
                deleted();
              })
            }
          >
            Delete conversation
          </button>
        </div>
      </Modal>
    );
  return (
    <Modal title="Profiles" onClose={close} lock={pending} extra="profiles">
      <div className="modes profile-select">
        {(["self", "partner"] as Speaker[]).map((s) => (
          <button
            key={s}
            aria-pressed={speaker === s}
            onClick={() => {
              selectSpeaker(s);
              if (trainingSpeaker) setTrainingSpeaker(s);
              setSource(undefined);
            }}
          >
            {s === "self" ? "Me" : chat.name}
          </button>
        ))}
      </div>
      <div className="voice-summary">
        <span>
          {metric(profile.stats.messages)} messages ·{" "}
          {metric(profile.stats.sessions)} sessions
        </span>
        {(
          [
            ["Questions", "questionRate"],
            ["Multiple bubbles", "multiBubbleRate"],
            ["Emoji", "emojiRate"],
          ] as const
        ).map(([label, key]) => {
          const value = Math.round(100 * Number(profile.stats[key] || 0));
          return (
            <div key={key}>
              <span>{label}</span>
              <meter min={0} max={100} value={value} aria-label={label} />
              <span>{value}%</span>
            </div>
          );
        })}
      </div>
      <details className="fold">
        <summary>
          Writing statistics <ChevronDown />
        </summary>
        <dl className="stats">
          {Object.entries(profile.stats ?? {})
            .filter(([, v]) => ["string", "number"].includes(typeof v))
            .map(([k, v]) => (
              <div key={k}>
                <dt>{statLabel(k)}</dt>
                <dd>
                  {typeof v === "number" && k.endsWith("Rate")
                    ? Math.round(v * 100) + "%"
                    : metric(v)}
                </dd>
              </div>
            ))}
        </dl>
      </details>
      {!!profile.observations?.length && (
        <details className="fold">
          <summary>
            Evidence <ChevronDown />
          </summary>
          {profile.observations.map((o, index) => (
            <div className="observation" key={index}>
              {o.text}
              <div className="references">
                {o.ids.map((id) => {
                  const i = chat.messages.findIndex((m) => m.id === id);
                  return i < 0 ? null : (
                    <button
                      key={id}
                      onClick={() => setSource(chat.messages[i])}
                    >
                      #{i + 1}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          {source && (
            <blockquote>
              {source.text}
              {!chat.fictional && (
                <button onClick={() => exclude(source.id)}>
                  {excluded.includes(source.id)
                    ? "Undo exclusion"
                    : "Exclude this message"}
                </button>
              )}
            </blockquote>
          )}
        </details>
      )}
      <label className="field">
        Voice correction
        <textarea
          rows={2}
          maxLength={500}
          value={corrections[speaker]}
          onChange={(e) =>
            setCorrections({ ...corrections, [speaker]: e.target.value })
          }
          placeholder="Describe how this speaker writes…"
        />
      </label>
      {!chat.fictional && (
        <details className="fold">
          <summary>
            Exclude messages{" "}
            {excluded.length > 0 ? "(" + excluded.length + ")" : ""}
            <ChevronDown />
          </summary>
          <input
            type="search"
            placeholder="Find source messages"
            aria-label="Find source messages"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setLimit(40);
            }}
          />
          <div className="preview-list scroll">
            {matches.slice(0, limit).map((m) => (
              <button
                key={m.id}
                className="preview-line"
                aria-pressed={excluded.includes(m.id)}
                onClick={() => exclude(m.id)}
              >
                <span>
                  <small>{m.speaker === "self" ? "Me" : chat.name}</small>
                  {m.text}
                </span>
                {excluded.includes(m.id) ? <Undo2 /> : <CircleOff />}
              </button>
            ))}
            {matches.length > limit && (
              <button onClick={() => setLimit((v) => v + 40)}>
                More messages
              </button>
            )}
          </div>
        </details>
      )}
      <details
        className="fold training-panel"
        ref={trainingPanel}
        open={!!trainingSpeaker}
        onToggle={(e) =>
          setTrainingSpeaker(e.currentTarget.open ? speaker : undefined)
        }
      >
        <summary>
          Local training {training.some((j) => active(j.status)) && <Busy />}
          <ChevronDown />
        </summary>
        <small>{available.message}</small>
        <label className="check">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          Both participants agree to local training.
        </label>
        {dirty && <small>Save your changes before training.</small>}
        <button
          className="dark-button"
          disabled={
            dirty ||
            !chat.trainingConsent ||
            pending ||
            available.blocked ||
            chat.jobs?.some((j) => isTraining(j) && active(j.status))
          }
          onClick={() =>
            action(async () => {
              await api("/api/training/jobs", "POST", {
                conversationId: chat.id,
                speaker,
              });
              await refresh();
            })
          }
        >
          Train {speaker === "self" ? "my voice" : chat.name}
          <ArrowRight />
        </button>
        {training.map((job) => (
          <Training
            key={job.id}
            initial={job}
            refresh={refresh}
            canActivate={consent && !dirty && chat.trainingConsent}
          />
        ))}
      </details>
      <ErrorLine error={error} />
      {excluded.length > 0 && (
        <p className="warning">
          Saving removes {excluded.length} messages from the source. This resets
          voice corrections and may invalidate runs and training.
        </p>
      )}
      <div className="actions">
        {!chat.fictional ? (
          <button
            className="red"
            disabled={pending}
            onClick={() => setConfirmed(true)}
          >
            <Trash2 />
            Delete
          </button>
        ) : (
          <small>Fictional conversation</small>
        )}
        <button
          className="primary"
          disabled={!dirty || pending}
          onClick={() => action(save)}
        >
          {pending ? <Busy /> : <Check />}Save changes
        </button>
      </div>
    </Modal>
  );
}

function Training({
  initial,
  refresh,
  canActivate,
}: {
  initial: Job;
  refresh: () => Promise<void>;
  canActivate: boolean;
}) {
  const [job, setJob] = useState(initial);
  const [review, setReview] = useState<Review>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const path = jobUrl(job.id);
  useEffect(() => setJob(initial), [initial]);
  useEffect(() => {
    if (!active(job.status)) return;
    let disposed = false;
    const timer = setTimeout(async () => {
      try {
        const updated = await api<Job>(path);
        if (disposed) return;
        setError("");
        setJob(updated);
        if (!active(updated.status)) await refresh();
      } catch (e) {
        if (!disposed) {
          setError(asError(e));
          setJob({ ...job });
        }
      }
    }, 1600);
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [job]);
  async function perform(op: string, choice?: string) {
    setPending(true);
    setError("");
    try {
      const result = await api<Job | Review>(
        path + "/" + op,
        !choice && op === "review" ? "GET" : "POST",
        choice ? { id: review?.pair?.id, choice } : undefined,
      );
      if (op === "review") {
        const next = result as Review;
        setReview(next);
        setJob((j) => ({ ...j, report: next.report }));
        if (!next.pair) await refresh();
      } else {
        setReview(undefined);
        await refresh();
      }
    } catch (e) {
      setError(asError(e));
    } finally {
      setPending(false);
    }
  }
  const { progress, meta } = job;
  const running = active(job.status);
  const report = review?.report ?? job.report;
  const label = job.active
    ? "Active adapter"
    : running
      ? meta
        ? "Evaluating"
        : "Training"
      : job.status === "completed"
        ? report
          ? "Evaluated"
          : "Trained"
        : job.status;
  return (
    <section className="job">
      <div className="job-header">
        <strong>{label}</strong>
        {job.created && (
          <small>
            {when(job.created)} · {when(job.created, true)}
          </small>
        )}
      </div>
      {running && (
        <div className="job-progress" role="status">
          <small>
            {progressText(job)}
            {progress?.loss != null
              ? " · " +
                (progress.loss / Math.LN2).toFixed(3) +
                " bits per token"
              : ""}
          </small>
          <progress
            value={progress?.total ? progress.step : undefined}
            max={progress?.total || 1}
          />
          <button disabled={pending} onClick={() => perform("cancel")}>
            {meta ? "Stop evaluation" : "Stop training"}
          </button>
        </div>
      )}
      <AdapterSummary meta={meta} report={report} />
      {!running && !!meta && (
        <div className="actions">
          {job.active ? (
            <button disabled={pending} onClick={() => perform("rollback")}>
              Roll back
            </button>
          ) : !report ? (
            <button
              disabled={pending || !canActivate}
              onClick={() => perform("evaluate")}
            >
              Evaluate
            </button>
          ) : (report.judged ?? 0) < (report.total ?? 0) && !review?.pair ? (
            <button
              disabled={pending || !canActivate}
              onClick={() => perform("review")}
            >
              Blind review
              <ArrowRight />
            </button>
          ) : (
            canPromote(report) && (
              <button
                className="primary"
                disabled={!canActivate || pending}
                onClick={() => perform("activate")}
              >
                Activate
              </button>
            )
          )}
        </div>
      )}
      {review?.pair && (
        <section className="blind">
          {review.pair.context.map((m, i) => (
            <div
              key={i}
              className={
                "message " + (m.speaker === "self" ? "self" : "partner")
              }
            >
              <Bubbles text={m.text} />
            </div>
          ))}
          <p>Which response sounds closer to this speaker?</p>
          {(["a", "b"] as const).map((choice) => (
            <button
              key={choice}
              className="quote"
              disabled={
                pending ||
                !canActivate ||
                review.pair!.a.trim() === review.pair!.b.trim()
              }
              onClick={() => perform("review", choice)}
            >
              <span>{choice.toUpperCase()}</span>
              {review.pair![choice]}
            </button>
          ))}
          <button
            disabled={pending || !canActivate}
            onClick={() => perform("review", "tie")}
          >
            Tie
          </button>
        </section>
      )}
      {error && review?.pair && (
        <button disabled={pending} onClick={() => perform("review")}>
          Refresh review
        </button>
      )}
      <ErrorLine error={error || job.error || ""} />
    </section>
  );
}
