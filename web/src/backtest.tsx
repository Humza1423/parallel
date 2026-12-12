import { useEffect, useMemo, useState, useRef, type FormEvent } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Equal,
  History,
  Plus,
  RotateCcw,
  Square,
} from "lucide-react";
import {
  type Conversation,
  type Speaker,
  api,
  active,
  jobUrl,
  asError,
  when,
} from "./model";
import {
  type Ballot,
  type BacktestJob,
  type BacktestReport,
  type Trial,
  type Part,
  timeline,
  totals,
  metrics,
  stages,
  names,
  valueText,
  validateTrial,
  signedBits,
} from "./bench";
import { Busy, ErrorLine } from "./ui";
import { Bubbles } from "./history";
import { Indicator } from "./indicator";
import "./backtest.css";

function Timeline({ history }: { history: ReturnType<typeof timeline> }) {
  const { sessions, counts, eligible } = history;
  const n = sessions.length;
  if (!n)
    return <div className="no-history">No replies for this speaker yet.</div>;
  const partitions: Part[] = ["training", "validation", "test"];
  const peak = sessions.reduce((max, s) => Math.max(s.replies, max), 1);
  const buckets = eligible ? partitions.map((key) => counts[key]) : [n];
  let start = 0;
  return (
    <figure className="timeline">
      <div className="bench-actions session-title">
        <small>Replies per session</small>
        <small>Oldest first</small>
      </div>
      <div
        className="session-plot"
        role="img"
        aria-label={n + " sessions containing replies, oldest first"}
      >
        {buckets.map((size, i) => {
          const data = sessions.slice(start, start + size);

          start += size;
          // Aggregate long conversations before rendering; preserve all split boundaries.
          const step = Math.max(1, Math.ceil(n / 72));
          const clusters = Array.from(
            { length: Math.ceil(data.length / step) },
            (_, j) => {
              const chunk = data.slice(j * step, (j + 1) * step);
              return {
                stamp: chunk[0].stamp,
                replies: chunk.reduce((sum, d) => sum + d.replies, 0),
                size: chunk.length,
              };
            },
          );
          return (
            <div
              key={i}
              style={{ flex: size }}
              className={eligible ? partitions[i] : "missing"}
            >
              {clusters.map((c, j) => (
                <span
                  key={j}
                  title={
                    when(c.stamp) +
                    " · " +
                    c.replies +
                    " replies across " +
                    c.size +
                    " session" +
                    (c.size === 1 ? "" : "s")
                  }
                >
                  <i
                    style={{
                      height: (100 * c.replies) / (peak * c.size) + "%",
                    }}
                  />
                  {n <= 12 && <b>{c.replies}</b>}
                </span>
              ))}
            </div>
          );
        })}
      </div>
      <figcaption>
        {eligible ? (
          partitions.map((k) => (
            <span key={k} className={k}>
              <i />
              {names[k]} <b>{counts[k]}</b>
            </span>
          ))
        ) : (
          <span>{n} of 3 sessions needed</span>
        )}
      </figcaption>
    </figure>
  );
}

function Setup({
  chat,
  launch,
  busy,
}: {
  chat: Conversation;
  launch: (data: Trial) => void;
  busy: boolean;
}) {
  const [speaker, setSpeaker] = useState<Speaker>("partner");
  const [limit, setLimit] = useState(8);
  const [repeats, setRepeats] = useState(2);
  const data = useMemo(
    () => timeline(chat.messages, speaker, chat.backtests?.[speaker]),
    [chat.messages, chat.backtests, speaker],
  );
  const count = Math.min(limit, data.counts.test);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!busy && data.eligible)
      launch({ conversationId: chat.id, speaker, limit, repeats });
  }
  return (
    <form className="test-setup" onSubmit={submit}>
      <div className="bench-actions">
        <span className="eyebrow">Historical backtest</span>
        <div className="speaker-switch">
          {(["partner", "self"] as const).map((s) => (
            <button
              type="button"
              key={s}
              aria-pressed={speaker === s}
              onClick={() => setSpeaker(s)}
            >
              {s === "partner" ? chat.name : "Me"}
            </button>
          ))}
          <Indicator selected={speaker} />
        </div>
      </div>
      <h1>
        Test {speaker === "self" ? "your" : chat.name + "’s"} <em>replies.</em>
      </h1>
      <p>
        Parallel and the plain model each predict a past reply. Pick the closer
        voice without seeing the original.
      </p>
      <Timeline history={data} />
      {data.eligible ? (
        <>
          <small className="case-estimate">
            {count === 1
              ? "1 blind comparison"
              : "Up to " + count + " blind comparisons"}{" "}
            · {repeats} {repeats === 1 ? "sample" : "samples"} per model per
            session
          </small>
          <details className="bench-options">
            <summary>
              Test settings <ChevronDown />
            </summary>
            <label>
              Maximum comparisons
              <input
                type="number"
                min="1"
                max="64"
                required
                value={limit || ""}
                onChange={(e) => setLimit(+e.target.value)}
              />
            </label>
            <label>
              Samples per model
              <input
                type="number"
                min="1"
                max="5"
                required
                value={repeats || ""}
                onChange={(e) => setRepeats(+e.target.value)}
              />
            </label>
            <small>
              Six hours of silence starts a new session. Memory uses earlier
              sessions. Repeats affect the averages, never the vote count.
            </small>
          </details>
        </>
      ) : (
        <p role="status">
          Choose a speaker with replies in at least three sessions, separated by
          six hours or more.
        </p>
      )}
      <button className="primary start-test" disabled={!data.eligible || busy}>
        {busy ? <Busy /> : <ArrowUpRight />}Start backtest
      </button>
    </form>
  );
}

function Running({
  job,
  cancel,
  busy,
}: {
  job: BacktestJob;
  cancel: () => void;
  busy: boolean;
}) {
  const { step = 0, total = 0, stage = "" } = job.progress ?? {};
  return (
    <section className="test-progress" role="status">
      <span className="eyebrow">
        <Busy /> {job.status === "queued" ? "Queued" : "Backtest in progress"}
      </span>
      <h1>
        {job.status === "queued"
          ? "Waiting for the model"
          : stages[stage] || "Preparing test"}
      </h1>
      <div className="progress-stripe">
        <i style={{ width: (total ? (step * 100) / total : 0) + "%" }} />
      </div>
      <div className="bench-actions">
        <span>
          {total ? step + " of " + total + " samples" : "Preparing local model"}
        </span>
        <button type="button" onClick={cancel} disabled={busy}>
          <Square />
          Cancel backtest
        </button>
      </div>
    </section>
  );
}

function BlindReview({
  review,
  speaker,
  vote,
  busy,
}: {
  review: Ballot;
  speaker: string;
  vote: (choice: string) => void;
  busy: boolean;
}) {
  const { pair, report } = review;
  if (!pair) return null;
  const same = pair.a.trim() === pair.b.trim();
  return (
    <section key={pair.id} className="blind-test">
      <div className="bench-actions">
        <span className="eyebrow">Blind comparison</span>
        <span aria-live="polite">
          {report.judged + 1} / {report.total}
        </span>
      </div>
      <h1>
        Which sounds more like <em>{speaker}?</em>
      </h1>
      <div
        className="lead-in scroll"
        ref={(el) => {
          if (el) el.scrollTop = el.scrollHeight;
        }}
      >
        {pair.context.map((m, i) => (
          <div
            className={"message " + (m.speaker === "self" ? "self" : "partner")}
            key={i}
          >
            <Bubbles text={m.text} />
          </div>
        ))}
      </div>
      <div className="answers">
        {(["a", "b"] as const).map((k) => (
          <button
            key={k}
            type="button"
            disabled={busy || same}
            onClick={() => vote(k)}
          >
            <span>{k.toUpperCase()}</span>
            <span>
              {pair[k].trim() === "<end>" || !pair[k].trim()
                ? "(No reply)"
                : pair[k]}
            </span>
          </button>
        ))}
      </div>
      <button
        className="tie"
        type="button"
        disabled={busy}
        onClick={() => vote("tie")}
      >
        <Equal />
        Tie
      </button>
      {same && <small>Identical replies count as a tie.</small>}
    </section>
  );
}

function Results({ report }: { report: BacktestReport }) {
  const votes = totals(report);
  const [mode, setMode] = useState<"profile" | "retrieval">("retrieval");
  if (!votes) return <p>No complete comparisons yet.</p>;
  const plain = report.modes.base,
    candidate = report.modes[mode];
  const enough = report.total >= 8;
  return (
    <section className="results">
      <div className="eyebrow">
        Blind votes · {report.total}{" "}
        {report.total === 1 ? "session" : "sessions"}
      </div>
      <div className="scoreline">
        <span>
          <strong>{votes.wins}</strong>Parallel
        </span>
        <span>
          <strong>{votes.ties}</strong>
          {votes.ties === 1 ? "Tie" : "Ties"}
        </span>
        <span>
          <strong>{votes.plain}</strong>Plain model
        </span>
      </div>
      <div className="vote-band" aria-hidden>
        {Array.from({ length: report.total }, (_, i) => (
          <i
            key={i}
            className={
              i < votes.wins
                ? "win"
                : i < votes.wins + votes.ties
                  ? "draw"
                  : "loss"
            }
          />
        ))}
      </div>
      {!enough && (
        <small>
          Small sample. These votes describe only the sessions tested.
        </small>
      )}
      <div className="metric-head">
        <h2>Reply metrics</h2>
        <div className="speaker-switch">
          <button
            type="button"
            aria-pressed={mode === "retrieval"}
            onClick={() => setMode("retrieval")}
          >
            Parallel
          </button>
          <button
            type="button"
            aria-pressed={mode === "profile"}
            onClick={() => setMode("profile")}
          >
            Profile only
          </button>
          <Indicator selected={mode} />
        </div>
      </div>
      <small>
        {candidate.samples} samples per model · {report.repeats} per session
      </small>
      {candidate.bits_per_token != null && plain.bits_per_token != null && (
        <section className="loss">
          <div className="loss-values">
            <div>
              <small>Plain · bits per token</small>
              <strong>{plain.bits_per_token.toFixed(3)}</strong>
            </div>
            <ArrowUpRight />
            <div>
              <small>
                {mode === "profile" ? "Profile" : "Parallel"} · bits per token
              </small>
              <strong>{candidate.bits_per_token.toFixed(3)}</strong>
            </div>
          </div>
          <small>
            Lower means the model assigned more probability to the actual
            replies.
          </small>
          {candidate.better_than_base != null &&
            candidate.scored_situations != null && (
              <small>
                Lower in {candidate.better_than_base} of{" "}
                {candidate.scored_situations}{" "}
                {candidate.scored_situations === 1 ? "situation" : "situations"}
                .
              </small>
            )}
          {candidate.delta_bits != null && (
            <details className="scoring-detail">
              <summary>
                Difference {signedBits(candidate.delta_bits)} bits per token{" "}
                <ChevronDown />
              </summary>
              <small>
                {candidate.scored_tokens} tokens scored.{" "}
                {candidate.truncated_replies
                  ? candidate.truncated_replies +
                    " replies shortened for scoring."
                  : ""}{" "}
                Negative values favor{" "}
                {mode === "profile" ? "the profile" : "Parallel"}.
              </small>
              {candidate.delta_interval95 && (
                <small>
                  Paired 95% bootstrap interval,{" "}
                  {signedBits(candidate.delta_interval95[0])} to{" "}
                  {signedBits(candidate.delta_interval95[1])} bits per token.
                </small>
              )}
            </details>
          )}
        </section>
      )}
      <div className="metric-grid legend">
        <span>Measure</span>
        <span />
        <span>Plain</span>
        <span>{mode === "profile" ? "Profile" : "Parallel"}</span>
      </div>
      {metrics.map((m) => {
        const a = plain[m.key],
          b = candidate[m.key];
        const scale =
          m.key === "length_error" ? Math.max(1, Math.ceil(Math.max(a, b))) : 1;
        return (
          <details key={m.key} className="metric-line">
            <summary className="metric-grid">
              <span>
                {m.label} {m.higher ? <ChevronUp /> : <ChevronDown />}
              </span>
              <span className="dot-track" aria-hidden>
                <i
                  style={{
                    left: (Math.min(a, b) * 100) / scale + "%",
                    width: (Math.abs(a - b) * 100) / scale + "%",
                  }}
                />
                <b style={{ left: (a * 100) / scale + "%" }} />
                <b style={{ left: (b * 100) / scale + "%" }} />
              </span>
              <span>{valueText(a, m.key)}</span>
              <strong>{valueText(b, m.key)}</strong>
            </summary>
            <small>
              {m.help} {m.higher ? "Higher" : "Lower"} is better.
            </small>
          </details>
        );
      })}
      <small>
        Arrows show the preferred direction. Select a measure for its
        definition.
      </small>
    </section>
  );
}

type Props = {
  chat: Conversation;
  change: (next: BacktestJob) => void;
  selection: string;
  select: (id: string) => void;
};
export function Backtest({ chat, change, selection, select }: Props) {
  const jobs = useMemo(
    () =>
      (
        (chat.jobs ?? []).filter((j) => j.kind === "backtest") as BacktestJob[]
      ).sort((a, b) => b.created - a.created),
    [chat.jobs],
  );
  const [review, setReview] = useState<Ballot>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const job = jobs.find((j) => j.id === selection);
  const waiting = jobs.find((j) => active(j.status));
  const pollId = selection || waiting?.id;
  useEffect(() => {
    if (!pollId) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const abort = new AbortController();
    async function poll() {
      try {
        const current = await api<BacktestJob>(
          jobUrl(pollId!),
          "GET",
          undefined,
          abort.signal,
        );
        if (current.kind !== "backtest" || current.conversationId !== chat.id)
          throw Error("That test is unavailable.");
        change(current);
        if (active(current.status)) timer = setTimeout(poll, 1200);
        if (selection && current.status === "completed") {
          const data = await api<Ballot>(
            jobUrl(selection) + "/review",
            "GET",
            undefined,
            abort.signal,
          );
          setReview(data);
        }
      } catch (e) {
        if (!abort.signal.aborted) setError(asError(e));
      }
    }
    void poll();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [selection, pollId, retry, chat.id, change]);
  async function act(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(asError(e));
    } finally {
      setBusy(false);
    }
  }
  function launch(data: Trial) {
    void act(async () => {
      const { id } = await api<{ id: string }>(
        "/api/backtests",
        "POST",
        validateTrial(data),
      );
      if (mounted.current) select(id);
    });
  }
  function cancel() {
    void act(async () => {
      await api(jobUrl(selection) + "/cancel", "POST");
      setRetry((n) => n + 1);
    });
  }
  function vote(choice: string) {
    void act(async () => {
      if (!review?.pair) return;
      const next = await api<Ballot>(jobUrl(selection) + "/review", "POST", {
        id: review.pair.id,
        choice,
      });
      setReview(next);
      if (job) change({ ...job, report: next.report });
    });
  }
  return (
    <div className="bench scroll">
      <div
        className={
          "bench-inner" +
          (selection ? " inspecting" : !jobs.length ? " first-test" : "")
        }
      >
        {selection ? (
          <>
            <div className="bench-actions">
              <button type="button" disabled={busy} onClick={() => select("")}>
                <ArrowLeft />
                All tests
              </button>
              <small>
                {job?.speaker === "self" ? "Me" : chat.name}{" "}
                {job &&
                  "· " + when(job.created) + " · " + when(job.created, true)}
              </small>
            </div>
            {job && active(job.status) ? (
              <Running job={job} cancel={cancel} busy={busy} />
            ) : job && job.status !== "completed" ? (
              <section className="test-progress">
                <h1>Backtest {job.status}</h1>
                {job.error && <p>{job.error}</p>}
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => select("")}
                >
                  <Plus />
                  New backtest
                </button>
              </section>
            ) : review ? (
              review.pair ? (
                <BlindReview
                  review={review}
                  speaker={job?.speaker === "self" ? "you" : chat.name}
                  vote={vote}
                  busy={busy}
                />
              ) : (
                <Results report={review.report} />
              )
            ) : (
              !error && (
                <div className="waiting">
                  <Busy />
                  Loading backtest
                </div>
              )
            )}
          </>
        ) : (
          <>
            <Setup chat={chat} launch={launch} busy={busy || !!waiting} />
            {!!jobs.length && (
              <section className="test-list">
                <h2>
                  <History />
                  Backtests
                </h2>
                {jobs.map((j) => (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => select(j.id)}
                    key={j.id}
                  >
                    <span>
                      <strong>
                        {j.speaker === "partner" ? chat.name : "Me"}
                      </strong>
                      <small>
                        {when(j.created)} · {when(j.created, true)}
                      </small>
                    </span>
                    <span>
                      {active(j.status) ? (
                        <Busy />
                      ) : j.status === "completed" ? (
                        j.report?.judged === j.report?.total ? (
                          "Results"
                        ) : (
                          "Review"
                        )
                      ) : (
                        j.status
                      )}
                      <ChevronRight />
                    </span>
                  </button>
                ))}
              </section>
            )}
          </>
        )}
        {error && (
          <div className="test-error">
            <ErrorLine error={error} />
            {selection && (
              <button
                onClick={() => {
                  setError("");
                  setRetry((t) => t + 1);
                }}
              >
                <RotateCcw />
                Retry
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
