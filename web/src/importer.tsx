import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  FileUp,
  Search,
  LockKeyhole,
  Trash2,
  Undo2,
} from "lucide-react";
import {
  api,
  asError,
  key,
  type Preview,
  type Thread,
  type Candidate,
  when,
} from "./model";
import { Modal, Busy, ErrorLine } from "./ui";

function updateSet(old: Set<string>, id: string) {
  const n = new Set(old);
  if (n.has(id)) n.delete(id);
  else n.add(id);
  return n;
}
export function Importer({
  close,
  done,
  persistent,
}: {
  close: () => void;
  done: (id: string) => void;
  persistent: boolean;
}) {
  const [preview, setPreview] = useState<Preview>();
  const [thread, setThread] = useState<Thread>();
  const [messages, setMessages] = useState<Candidate[]>([]);
  const [self, setSelf] = useState("");
  const [exclude, setExclude] = useState<Set<string>>(() => new Set());
  const [consent, setConsent] = useState(false);
  const [train, setTrain] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [file, setFile] = useState<File>();
  const previewPath = useRef("");
  async function release() {
    const path = previewPath.current;
    previewPath.current = "";
    if (path) await api(path, "DELETE").catch(() => {});
  }
  useEffect(
    () => () => {
      void release();
    },
    [],
  );
  async function run(task: () => Promise<void>) {
    try {
      setPending(true);
      setError("");
      await task();
    } catch (e) {
      setError(asError(e));
    } finally {
      setPending(false);
    }
  }
  function reset() {
    setQuery("");
    setPage(0);
    setError("");
    setSelf("");
    setExclude(new Set());
    setTrain(false);
    setMessages([]);
    setThread(undefined);
  }
  async function upload() {
    if (!file || !consent) return;
    if (file.size > 32 * 1024 * 1024)
      throw Error("Choose a file under 32 MiB.");
    const data = new FormData();
    data.set("file", file);
    const result = await api<Preview>("/api/imports/preview", "POST", data);
    previewPath.current = "/api/imports/" + key(result.key);
    setPreview(result);
    setFile(undefined);
  }
  async function open(t: Thread) {
    const list = await api<{ messages: Candidate[] }>(
      previewPath.current + "/" + key(t.key),
    );
    reset();
    setThread(t);
    setMessages(list.messages);
  }
  async function commit() {
    if (!self || !thread || !preview || !consent) return;
    const result = await api<{ id: string }>("/api/imports/commit", "POST", {
      key: preview.key,
      threadKey: thread.key,
      self,
      excluded: [...exclude],
      consent,
      trainingConsent: train,
    });
    await release();
    done(result.id);
  }
  const rows = query
    ? messages.filter((m) => m.text.toLowerCase().includes(query.toLowerCase()))
    : messages;
  const both = thread?.participants.every((person) =>
    messages.some((m) => m.sender === person && !exclude.has(m.id)),
  );
  return (
    <Modal
      title={
        thread
          ? "Review messages"
          : preview
            ? "Choose a chat"
            : "Import Instagram"
      }
      onClose={close}
      lock={pending}
      extra="import-sheet"
    >
      {!preview ? (
        <>
          <p>
            Choose an Instagram message export in JSON or ZIP format. Up to 32
            MiB.
          </p>
          <details className="fold">
            <summary>How to get your messages</summary>
            <ol>
              <li>
                Open Accounts Center in Instagram and select Your information
                and permissions.
              </li>
              <li>
                Export your information to your device. Choose Messages, JSON
                and the date range.
              </li>
              <li>
                For a large archive, zip only the message JSON files from one
                inbox folder.
              </li>
            </ol>
          </details>
          <label className="upload">
            <FileUp />
            <span>{file?.name || "Choose a file or drop it here"}</span>
            <input
              type="file"
              accept=".json,.zip,application/zip,application/json"
              onChange={(e) => {
                setFile(e.target.files?.[0]);
                setError("");
              }}
            />
          </label>
          <small className="privacy">
            <LockKeyhole />
            Processed on this Mac.{" "}
            {persistent
              ? "Imported messages are saved locally until deleted."
              : "Imports last for this server session."}
          </small>
          <label className="check">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            I have permission from both people to process these messages
            locally, build profiles and simulate conversations.
          </label>
          <div className="actions">
            <button onClick={close}>Cancel</button>
            <button
              className="primary"
              disabled={!file || !consent || pending}
              onClick={() => run(upload)}
            >
              {pending ? <Busy /> : <ArrowRight />}Preview
            </button>
          </div>
        </>
      ) : !thread ? (
        <>
          <div className="find">
            <Search />
            <input
              aria-label="Search conversations"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search conversations"
            />
          </div>
          <div className="preview-list scroll">
            {preview.threads
              .filter((t) => t.name.toLowerCase().includes(query.toLowerCase()))
              .map((t) => (
                <button
                  type="button"
                  className="thread"
                  key={t.key}
                  onClick={() => run(() => open(t))}
                  disabled={pending || t.participants.length !== 2}
                >
                  <span>
                    {t.name}
                    <small>
                      {t.count.toLocaleString()} messages · {when(t.first)} –{" "}
                      {when(t.last)}
                    </small>
                  </span>
                  {t.participants.length === 2 ? (
                    <ArrowRight />
                  ) : (
                    <small>Two speakers only</small>
                  )}
                </button>
              ))}
            {!preview.threads.length && (
              <p>No supported conversations found.</p>
            )}
          </div>
          <button
            className="back"
            disabled={pending}
            onClick={() =>
              run(async () => {
                await release();
                reset();
                setPreview(undefined);
                setConsent(false);
              })
            }
          >
            <ArrowLeft />
            Choose another file
          </button>
        </>
      ) : (
        <>
          <label className="field">
            Which person are you?
            <select value={self} onChange={(e) => setSelf(e.target.value)}>
              <option value="">Choose your name</option>
              {thread.participants.map((person) => (
                <option value={person} key={person}>
                  {person}
                </option>
              ))}
            </select>
          </label>
          <div className="find">
            <Search />
            <input
              type="search"
              aria-label="Search messages"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(0);
              }}
              placeholder="Find a message to exclude"
            />
          </div>
          <div className="preview-list scroll" key={page}>
            {rows.slice(page * 40, (page + 1) * 40).map((m) => (
              <button
                type="button"
                key={m.id}
                aria-pressed={exclude.has(m.id)}
                className="preview-line"
                onClick={() => setExclude(updateSet(exclude, m.id))}
              >
                <span>
                  <small>
                    {m.sender} · {when(m.timestamp)} {when(m.timestamp, true)}
                  </small>
                  {m.text}
                </span>
                {exclude.has(m.id) ? (
                  <Undo2 aria-label="Include" />
                ) : (
                  <Trash2 aria-label="Exclude" />
                )}
              </button>
            ))}
          </div>
          <div className="actions pagination">
            <button disabled={!page} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            <small>
              {rows.length ? 1 + page * 40 : 0}–
              {Math.min(rows.length, (page + 1) * 40)} of {rows.length}
            </small>
            <button
              disabled={(page + 1) * 40 >= rows.length}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={train}
              onChange={(e) => setTrain(e.target.checked)}
            />
            Both people also consent to optional local model training.
          </label>
          <small>
            {exclude.size} excluded · Training requires a separate start.
          </small>
          <div className="actions">
            <button disabled={pending} onClick={reset}>
              <ArrowLeft />
              Chats
            </button>
            <button
              className="primary"
              disabled={pending || !both || !self}
              onClick={() => run(commit)}
            >
              {pending ? <Busy /> : <Check />}Import{" "}
              {messages.length - exclude.size}
            </button>
          </div>
        </>
      )}
      <ErrorLine error={error} />
    </Modal>
  );
}
