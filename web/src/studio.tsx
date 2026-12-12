import { Indicator } from "./indicator";
import { Motif } from "./motif";
import { Voice, Sources, unpack } from "./voice";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUpRight,
  Check,
  ChevronsRight,
  Edit3,
  GitFork,
  MessageCircle,
  Plus,
  SlidersHorizontal,
  Square,
} from "lucide-react";
import {
  type Conversation,
  type Run,
  type Branch,
  type Line,
  LANES,
  active,
  api,
  asError,
  runUrl,
  visibleTurns,
  evidence,
  messageEnd,
  startInput,
  turnGroups,
  forkPoints,
  forkStart,
} from "./model";
import { Modal, IconButton, ErrorLine, Busy } from "./ui";
import { Anchor, Bubbles, History } from "./history";

type Play = (path: string, input: unknown) => Promise<void>;

export function Compose({
  hidden,
  contact,
  styles,
  saveStyles,
  play,
  working,
  initialAnchor,
}: {
  contact: Conversation;
  styles: string[];
  saveStyles: (styles: string[]) => Promise<void>;
  play: Play;
  working: boolean;
  initialAnchor?: string;
  hidden?: boolean;
}) {
  const [anchorId, setAnchorId] = useState(
    initialAnchor ?? contact.messages.at(-1)?.id,
  );
  const anchor =
    contact.messages.find((m) => m.id === anchorId) ?? contact.messages.at(-1);
  const [topic, setTopic] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState(12);
  const [custom, setCustom] = useState(styles);
  const [editing, setEditing] = useState<number | null>(null);
  const [error, setError] = useState("");
  const selected = !!anchor && anchor.id !== contact.messages.at(-1)?.id;
  const exact = !!draft.trim();
  const submit = () => {
    try {
      if (topic !== null && !topic.trim())
        throw Error("Enter the new topic first.");
      const body = startInput({
        conversationId: contact.id,
        anchorId: anchor?.id ?? "",
        topic: topic || "",
        draft,
        styles: custom,
        turns,
      });
      setError("");
      void play("/api/runs", body);
    } catch (e) {
      setError(asError(e));
    }
  };
  if (hidden) return null;
  return (
    <div className="compose-workbench">
      <History contact={contact} anchor={anchor} onSelect={setAnchorId} />
      <div className="writing">
        <div className="controls">
          <h1 className="compose-title">
            {topic === null ? (
              <>
                Reply to <em>{contact.name}.</em>
              </>
            ) : (
              <>
                New <em>topic.</em>
              </>
            )}
          </h1>
          <div className="control-top">
            <div className="modes">
              <button
                aria-pressed={topic === null}
                onClick={() => {
                  setTopic(null);
                  setError("");
                }}
              >
                <MessageCircle />
                Reply
              </button>
              <button
                aria-pressed={topic !== null}
                onClick={() => {
                  setTopic("");
                  setError("");
                }}
              >
                <Plus />
                New topic
              </button>
              <Indicator selected={topic === null ? "reply" : "new"} />
            </div>
            <button className="settings-link" onClick={() => setEditing(3)}>
              <SlidersHorizontal />
              {turns} turns
            </button>
          </div>
          {selected && (
            <div className="reply-at">
              <span>After</span>
              <span className="excerpt">{anchor?.text}</span>
              <button onClick={() => setAnchorId(contact.messages.at(-1)?.id)}>
                Use latest
              </button>
            </div>
          )}
          {topic !== null && (
            <input
              id="topic"
              autoFocus
              className="topic"
              value={topic}
              maxLength={1500}
              placeholder="What would you like to bring up?"
              aria-label="New topic"
              onChange={(e) => setTopic(e.target.value)}
            />
          )}
          <div className="composer">
            <textarea
              aria-label="Exact first reply"
              value={draft}
              maxLength={1500}
              rows={1}
              placeholder="Optional first reply…"
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !working)
                  submit();
              }}
            />
            <button
              className="primary"
              onClick={submit}
              disabled={!anchor || working}
            >
              Run three ways{working ? <Busy /> : <ArrowUpRight />}
            </button>
          </div>
          <div className="style-row">
            {custom.map((style, i) => (
              <button
                key={i}
                onClick={() => setEditing(i)}
                title={
                  i === 0 && exact ? "Use my draft, then my profile" : style
                }
              >
                <Motif i={i} />
                <span className="voice-description">
                  <span>{i === 0 && exact ? "Me" : caption(style, i)}</span>
                  <small>
                    {i === 0 && exact
                      ? "Start with your draft"
                      : unpack(style)
                          .description.split(/\s+[—–-]\s+/)
                          .slice(1)
                          .join(" ")
                          .split(".")[0]}
                  </small>
                </span>
                <Edit3 />
              </button>
            ))}
          </div>
          {exact && (
            <small className="draft-note">
              Me starts with your exact text. The other two write their own.
            </small>
          )}
          <ErrorLine error={error} onClear={() => setError("")} />
        </div>
      </div>
      {editing !== null && (
        <StyleSheet
          initial={custom}
          turns={turns}
          which={editing}
          draft={exact}
          saveStyles={saveStyles}
          done={(s, n) => {
            setCustom(s);
            setTurns(n);
            setEditing(null);
          }}
          close={() => setEditing(null)}
        />
      )}
    </div>
  );
}

export function caption(style: string, i: number) {
  const raw = unpack(style)
    .description.split(/\s+[—–-]\s+/)[0]
    .trim();
  return raw ? (raw.length > 25 ? raw.slice(0, 23) + "…" : raw) : LANES[i];
}

export function StyleSheet({
  initial,
  turns,
  which,
  draft,
  saveStyles,
  done,
  close,
}: {
  initial: string[];
  turns: number;
  which: number;
  draft: boolean;
  saveStyles: (s: string[]) => Promise<void>;
  done: (s: string[], n: number) => void;
  close: () => void;
}) {
  const [values, setValues] = useState(initial);
  const [repeat, setRepeat] = useState(turns);
  const [persist, setPersist] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal title="Run settings" lock={saving} onClose={close}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setSaving(true);
          try {
            if (values.some((v) => !unpack(v).description.trim()))
              throw Error("Give each lane a personality.");
            if (persist) await saveStyles(values);
            done(values, repeat);
          } catch (e) {
            setError(asError(e));
          } finally {
            setSaving(false);
          }
        }}
      >
        <div className="turn-input">
          <label htmlFor="turns">Turns per lane</label>
          <input
            autoFocus={which === 3}
            type="number"
            id="turns"
            required
            min={2}
            max={40}
            value={repeat || ""}
            onChange={(e) => setRepeat(Number(e.target.value))}
          />
        </div>
        <small>
          Give each personality a short name followed by an em dash and a
          description.
        </small>
        {values.map((s, i) => (
          <Voice
            key={i}
            value={s}
            initial={which === i}
            index={i}
            caption={
              i === 0 && draft ? "Replaced by Me for this draft" : caption(s, i)
            }
            change={(text) =>
              setValues(values.map((v, j) => (i === j ? text : v)))
            }
          />
        ))}
        <label className="check">
          <input
            type="checkbox"
            checked={persist}
            onChange={(e) => setPersist(e.target.checked)}
          />
          Save personalities as defaults
        </label>
        <ErrorLine error={error} />
        <div className="actions">
          <button
            type="button"
            onClick={() => {
              setRepeat(12);
              setValues([
                "Nonchalant — relaxed and understated. Give things room. Keep it casual and low key, without being dismissive.",
                "Kind & Outgoing — express warmth, show curiosity and take initiative. Let your enthusiasm come through naturally.",
                "Direct — say what you mean. Make a concrete suggestion or state your preference clearly, without pressure.",
              ]);
            }}
          >
            Reset
          </button>
          <button className="primary" disabled={saving}>
            {saving ? <Busy /> : <Check />}Apply
          </button>
        </div>
      </form>
    </Modal>
  );
}

function heading(i: number, run: Run) {
  if (run.fork?.branch !== i && i === 0 && run.draft) return "Me";
  return caption(run.styles[i] || "", i);
}
type Focus = { branch: number; id: string };
function Lane({
  run,
  index,
  branch,
  through,
  focus,
  chooseFork,
  openStyle,
  live,
  chosen,
  name,
}: {
  run: Run;
  index: number;
  branch: Branch;
  through: number | null;
  focus: Focus | null;
  chooseFork: (n: number) => void;
  openStyle: () => void;
  live: boolean;
  chosen: boolean;
  name: string;
}) {
  const [paused, setPaused] = useState(false);
  const column = useRef<HTMLDivElement>(null);
  const pointer = useRef<HTMLDivElement>(null);
  const messages = visibleTurns(branch, through);
  const canFork = !live && branch.messages.length > 0;
  const waiting = live && through === null && active(branch.status);
  useLayoutEffect(() => {
    if (column.current && !paused)
      column.current.scrollTop = column.current.scrollHeight;
  }, [messages.length, waiting, chosen, paused]);
  useLayoutEffect(() => {
    if (pointer.current && focus?.branch === index)
      pointer.current.scrollIntoView({ block: "nearest" });
    else if (column.current)
      column.current.scrollTop = column.current.scrollHeight;
  }, [focus, through]);
  return (
    <section
      className={"lane" + (chosen ? " selected" : "")}
      aria-label={heading(index, run)}
    >
      <div className="lane-head">
        <button onClick={openStyle} className="lane-name">
          <Motif i={index} />
          <h2>{heading(index, run)}</h2>
        </button>
        {canFork && (
          <IconButton
            label={"Fork " + heading(index, run)}
            onClick={() => chooseFork(forkStart(branch, through))}
          >
            <GitFork />
          </IconButton>
        )}
      </div>
      <div
        ref={column}
        role="log"
        tabIndex={0}
        className="lane-body scroll"
        onScroll={(e) => {
          const v = e.currentTarget;
          setPaused(v.scrollHeight - v.scrollTop - v.clientHeight > 64);
        }}
      >
        {messages.map((m, j) => {
          const turn = m.turn ?? j + 1,
            highlight = focus?.branch === index && focus.id === m.id;
          const endOfTurn = messages[j + 1]?.turn !== turn;
          const lastShared =
            endOfTurn &&
            run.fork?.branch === index &&
            run.fork.through === turn;
          return (
            <div
              key={m.id}
              ref={highlight ? pointer : undefined}
              className={
                "turn" +
                (j > 0 && messages[j - 1].turn === turn ? " adjacent" : "") +
                (highlight ? " cited" : "")
              }
            >
              <div className={"message " + m.speaker}>
                <span className="sr-only">
                  {m.speaker === "self" ? "Me" : name}
                </span>
                <Bubbles text={m.text} />
                {canFork && endOfTurn && turn < 40 && (
                  <IconButton
                    label={"Fork after turn " + turn}
                    className="fork-at"
                    onClick={() => chooseFork(turn)}
                  >
                    <GitFork size={14} />
                  </IconButton>
                )}
              </div>
              {lastShared && <div className="date">New path</div>}
            </div>
          );
        })}
        {waiting && (
          <span className="typing" role="status" aria-label="Generating">
            <i />
            <i />
            <i />
          </span>
        )}
        {branch.error && <ErrorLine error={branch.error} />}
      </div>
      {paused && (
        <IconButton
          className="down"
          label="Newest turn"
          onClick={() => setPaused(false)}
        >
          <ArrowDown />
        </IconButton>
      )}
      <small className="lane-state">
        {messages.at(-1)?.turn ?? messages.length} /{" "}
        {run.fork && run.fork.branch !== index
          ? (turnGroups(branch).at(-1)?.turn ?? 0)
          : run.turns}
        <span>{branch.status}</span>
      </small>
    </section>
  );
}

export function Arena({
  run,
  contact,
  play,
  working,
  onCancel,
  openRun,
}: {
  run: Run;
  contact: Conversation;
  play: Play;
  working: boolean;
  onCancel: () => void;
  openRun: (id: string) => void;
}) {
  const [index, setIndex] = useState(0);
  const [through, setThrough] = useState<number | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [review, setReview] = useState(false);
  const [fork, setFork] = useState<{ i: number; n: number } | null>(null);
  const [info, setInfo] = useState<number | null>(null);
  const [style, setStyle] = useState("");
  const [parent, setParent] = useState<Run>();
  const live = active(run.status);
  const max = messageEnd(run);
  const anchor = contact.messages.find((m) => m.id === run.anchorId);
  useEffect(() => {
    if (!run.fork) return;
    const c = new AbortController();
    api<Run>(runUrl(run.fork.parent), "GET", undefined, c.signal)
      .then(setParent)
      .catch(() => {});
    setIndex(run.fork.branch);
    return () => c.abort();
  }, [run.fork?.parent]);
  function jump(i: number, m: Line) {
    setReview(false);
    setIndex(i);
    setThrough(null);
    setFocus({ branch: i, id: m.id });
  }
  return (
    <>
      <ErrorLine error={run.error || ""} />
      <Anchor contact={contact} anchor={anchor}>
        {run.topic && <span className="excerpt topic-name">{run.topic}</span>}
        {run.fork && (
          <button onClick={() => openRun(run.fork!.parent)}>Original ↗</button>
        )}
      </Anchor>
      <div className="tabs">
        {run.styles.map((_, i) => (
          <button
            key={i}
            aria-pressed={i === index}
            onClick={() => setIndex(i)}
          >
            {heading(i, run)}
          </button>
        ))}
        <Indicator selected={index} />
      </div>
      <div className="lanes">
        {run.branches.map((b, i) => (
          <Lane
            key={i}
            run={run}
            index={i}
            branch={b}
            live={live}
            chosen={index === i}
            through={through}
            focus={focus}
            name={contact.name}
            openStyle={() => setInfo(i)}
            chooseFork={(n) => {
              setStyle(run.styles[i]);
              setFork({ i, n });
            }}
          />
        ))}
      </div>
      <div className="playback">
        <label htmlFor="scrub">Turn {through ?? max}</label>
        <input
          id="scrub"
          type="range"
          aria-label="Replay turns"
          min={0}
          max={max}
          disabled={!max}
          value={through ?? max}
          onChange={(e) => {
            setFocus(null);
            setThrough(+e.target.value);
          }}
        />
        <button
          className="latest"
          onClick={() => {
            setFocus(null);
            setThrough(null);
          }}
        >
          Latest
          <ChevronsRight />
        </button>
        {live ? (
          <button className="dark-button" disabled={working} onClick={onCancel}>
            <Square fill="currentColor" />
            Stop
          </button>
        ) : (
          <button
            className="primary"
            onClick={() => setReview(true)}
            disabled={!max}
          >
            Compare
            <ArrowUpRight />
          </button>
        )}
      </div>
      {info !== null && (
        <Modal title={heading(info, run)} onClose={() => setInfo(null)}>
          <p>
            {info === 0 && run.draft && run.fork?.branch !== 0
              ? "Your exact reply, continued in your voice."
              : run.styles[info]}
          </p>
          <Sources contact={contact} branch={run.branches[info]} />
          {run.branches[info]?.messages.length > 0 && !live && (
            <button
              className="primary"
              onClick={() => {
                setFork({ i: info, n: 0 });
                setStyle(run.styles[info]);
                setInfo(null);
              }}
            >
              <GitFork />
              Try another style
            </button>
          )}
        </Modal>
      )}
      {fork && (
        <Modal
          title="Fork this lane"
          onClose={() => setFork(null)}
          lock={working}
        >
          <label className="field">
            Keep through
            <select
              value={fork.n}
              onChange={(e) => setFork({ ...fork, n: +e.target.value })}
            >
              <option value={0}>Shared history only</option>
              {forkPoints(run.branches[fork.i]).map((m) => (
                <option key={m.turn} value={m.turn}>
                  Turn {m.turn} · {m.speaker === "self" ? "Me" : contact.name}
                </option>
              ))}
            </select>
          </label>
          <blockquote>
            {fork.n
              ? turnGroups(run.branches[fork.i]).find((m) => m.turn === fork.n)
                  ?.text
              : anchor?.text}
          </blockquote>
          <label className="field">
            New personality
            <textarea
              rows={4}
              maxLength={1000}
              value={style}
              onChange={(e) => setStyle(e.target.value)}
            />
          </label>
          <small>
            The other two lanes stay as they are. The original remains in your
            runs.
          </small>
          <div className="actions">
            <button onClick={() => setFork(null)}>Cancel</button>
            <button
              className="primary"
              disabled={!style.trim() || working}
              onClick={() => {
                void play(runUrl(run.id) + "/fork", {
                  branch: fork.i,
                  through: fork.n,
                  style,
                });
                setFork(null);
              }}
            >
              <GitFork />
              Run fork
            </button>
          </div>
        </Modal>
      )}
      {review && (
        <Modal
          title="Compare"
          extra="comparison"
          onClose={() => setReview(false)}
        >
          <small>
            Simulated conversations. Choose a quote to see its context.
          </small>
          <div className="readings">
            {run.branches.map((b, i) => {
              const mine = turnGroups(b).filter((m) => m.speaker === "self");
              const words = mine.reduce(
                (n, m) => n + m.text.trim().split(/\s+/).length,
                0,
              );
              const seen = new Set<string>();
              return (
                <section key={i}>
                  <h3>{heading(i, run)}</h3>
                  <small>
                    {mine.length
                      ? Math.round((words / mine.length) * 10) / 10 +
                        " words per outgoing turn"
                      : "No outgoing turns"}
                  </small>
                  {run.comparison
                    ?.filter((c) => c.branch === i)
                    .map((note, j) => (
                      <div key={j}>
                        <p>{note.text}</p>
                        {evidence(b, note.ids || [])
                          .filter((m) => {
                            if (seen.has(m.id)) return false;
                            seen.add(m.id);
                            return true;
                          })
                          .map((m) => (
                            <button
                              key={m.id}
                              className="quote"
                              onClick={() => jump(i, m)}
                            >
                              <span>Turn {m.turn} ↗</span>
                              {m.text}
                            </button>
                          ))}
                      </div>
                    ))}
                  {!run.comparison?.some((c) => c.branch === i) && (
                    <p>No review available.</p>
                  )}
                </section>
              );
            })}
          </div>
          {run.fork && parent && (
            <div className="pair">
              <h3>After turn {run.fork.through}</h3>
              <div className="split">
                <strong>Original</strong>
                <strong>New path</strong>
              </div>
              {Array.from(
                {
                  length: Math.max(
                    0,
                    Math.max(
                      turnGroups(parent.branches[run.fork.branch]).length,
                      turnGroups(run.branches[run.fork.branch]).length,
                    ) - run.fork.through,
                  ),
                },
                (_, j) => {
                  const n = j + run.fork!.through,
                    i = run.fork!.branch;
                  return (
                    <div className="split" key={n}>
                      <span>
                        {turnGroups(parent.branches[i])[n]?.text || "—"}
                      </span>
                      <span>{turnGroups(run.branches[i])[n]?.text || "—"}</span>
                    </div>
                  );
                },
              )}
            </div>
          )}
        </Modal>
      )}
    </>
  );
}
