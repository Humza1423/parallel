import { useState, useEffect, useCallback, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  X,
  PanelLeft,
  Settings,
  Plus,
  Moon,
  Sun,
  Users,
  ArrowUpFromLine,
  ArrowUpRight,
  History,
  LockKeyhole,
} from "lucide-react";
import {
  active,
  api,
  asError,
  chatUrl,
  runUrl,
  when,
  type Conversation,
  type Speaker,
  type Index,
} from "./model";
import { useRun } from "./streams";
import {
  Brand,
  Portrait,
  Credits,
  Modal,
  IconButton,
  Busy,
  ErrorLine,
  Loading,
} from "./ui";
import { Importer } from "./importer";
import { trainingRoute } from "./training";
import { Profiles } from "./profiles";
import { Compose, Arena } from "./studio";
import "./style.css";
import { Backtest } from "./backtest";
import { type BacktestJob } from "./bench";
import { Indicator } from "./indicator";
import "./workbench.css";

function App() {
  const [state, setState] = useState<Index>();
  const [revision, setRevision] = useState(0);
  const first = useRef(true);
  const [id, setId] = useState("");
  const [conversation, setConversation] = useState<Conversation>();
  const [run, setRun] = useState("");
  const [testing, setTesting] = useState(false);
  const [selection, select] = useState("");
  const updateJob = useCallback((next: BacktestJob) => {
    setConversation((old) => {
      if (!old || old.id !== next.conversationId) return old;
      const jobs = [next, ...(old.jobs ?? []).filter((j) => j.id !== next.id)];
      return { ...old, jobs };
    });
  }, []);
  const [panel, setPanel] = useState("");
  const [trainingSpeaker, setTrainingSpeaker] = useState<Speaker>();
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [dark, setDark] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [anchor, setAnchor] = useState("");
  const chat = conversation?.id === id ? conversation : undefined;
  const index = useCallback(async () => {
    try {
      const data = await api<Index>("/api/state");
      setState(data);
      if (first.current) {
        first.current = false;
        const saved = trainingRoute(
          location.hash,
          data.conversations.map((c) => c.id),
        );
        if (saved) {
          setId(saved.id);
          setTrainingSpeaker(saved.speaker);
          setPanel("profile");
          return;
        }
        const [prefix, target, testId = ""] = location.hash.split("/");
        if (
          prefix === "#backtest" &&
          data.conversations.some((c) => c.id === target)
        ) {
          setId(target);
          setTesting(true);
          select(testId);
          return;
        }
        const restored = data.runs.find(
          (r) => location.hash === "#run/" + r.id,
        );
        if (restored) {
          setRun(restored.id);
          setId(restored.conversationId);
          return;
        }
      }
      setId((last) =>
        data.conversations.some((c) => c.id === last)
          ? last
          : data.conversations[0]?.id || "",
      );
    } catch (e) {
      setError(asError(e));
    }
  }, []);
  const current = useRun(run, index);
  useEffect(() => {
    if (state)
      history.replaceState(
        null,
        "",
        location.pathname +
          location.search +
          (panel === "profile" && trainingSpeaker
            ? "#training/" + id + "/" + trainingSpeaker
            : testing
              ? "#backtest/" + id + (selection ? "/" + selection : "")
              : run
                ? "#run/" + run
                : ""),
      );
  }, [run, !!state, testing, id, selection, trainingSpeaker, panel]);
  useEffect(() => {
    void index();
  }, [index]);
  useEffect(() => {
    if (!state?.runs.some((r) => r.id !== run && active(r.status))) return;
    const t = setInterval(index, 4000);
    return () => clearInterval(t);
  }, [run, state, index]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawer(false);
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (!id) return;
    const c = new AbortController();
    api<Conversation>(chatUrl(id), "GET", undefined, c.signal)
      .then(setConversation)
      .catch((e) => {
        if (!c.signal.aborted) setError(asError(e));
      });
    return () => c.abort();
  }, [id, revision]);
  function choose(id: string, run = "", anchor = "") {
    setPanel("");
    setTrainingSpeaker(undefined);
    setDrawer(false);
    setTesting(false);
    select("");
    setAnchor(anchor);
    setRun(run);
    setId(id);
    setError("");
  }
  async function refresh() {
    const data = await api<Conversation>(chatUrl(id));
    setConversation(data);
    if (run && !data.messages.some((m) => m.id === current.data?.anchorId))
      setRun("");
    await index();
  }
  async function play(path: string, input: unknown) {
    setError("");
    setWorking(true);
    try {
      const res = await api<{ id: string }>(path, "POST", input);
      if (!path.endsWith("/cancel")) setRun(res.id);
      await index();
    } catch (e) {
      setError(asError(e));
    } finally {
      setWorking(false);
    }
  }
  if (!state)
    return error ? (
      <div className="loading">
        <ErrorLine error={error} />
        <button
          onClick={() => {
            setError("");
            void index();
          }}
        >
          Retry
        </button>
      </div>
    ) : (
      <Loading />
    );
  const close = () => {
    setPanel("");
    setTrainingSpeaker(undefined);
  };
  return (
    <div
      className={
        "workspace" + (drawer ? " open" : "") + (collapsed ? " closed" : "")
      }
    >
      {drawer && (
        <button
          className="backdrop"
          aria-label="Dismiss sidebar"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside>
        <header>
          <Brand />
          {drawer && (
            <IconButton
              label="Close conversations"
              onClick={() => setDrawer(false)}
            >
              <X />
            </IconButton>
          )}
          <IconButton
            label="Import a conversation"
            onClick={() => {
              setDrawer(false);
              setPanel("import");
            }}
          >
            <ArrowUpFromLine />
          </IconButton>
        </header>
        <nav className="scroll">
          <h4>Conversations</h4>
          {state.conversations.map((c) => (
            <button
              key={c.id}
              className="contact"
              aria-current={id === c.id && (!run || testing)}
              onClick={() => choose(c.id)}
            >
              <Portrait contact={c} />
              <div>
                <strong>{c.name}</strong>
                <small>{testing ? c.count + " messages" : c.last}</small>
              </div>
            </button>
          ))}
          <button
            className="import-link"
            onClick={() => {
              setDrawer(false);
              setPanel("import");
            }}
          >
            <Plus />
            Import chat
          </button>
          {!!state.runs.length && <h4>Recent runs</h4>}
          {state.runs.map((r) => (
            <button
              key={r.id}
              aria-current={r.id === run && !testing}
              className="recent"
              onClick={() => choose(r.conversationId, r.id)}
            >
              {active(r.status) ? <Busy /> : <History />}
              <span>
                {
                  state.conversations.find((c) => c.id === r.conversationId)
                    ?.name
                }{" "}
                <small>{r.status}</small>
              </span>
              <time title={when(r.created)}>{when(r.created, true)}</time>
            </button>
          ))}
        </nav>
        <footer>
          <button
            onClick={() => {
              setDrawer(false);
              setPanel("settings");
            }}
          >
            <Settings />
            Settings
          </button>
          <IconButton
            label={dark ? "Light mode" : "Dark mode"}
            onClick={() => setDark(!dark)}
          >
            {dark ? <Sun /> : <Moon />}
          </IconButton>
        </footer>
      </aside>
      <main>
        <header className="bar">
          <IconButton
            label="Conversations"
            onClick={() =>
              matchMedia("(max-width: 950px)").matches
                ? setDrawer(true)
                : setCollapsed(!collapsed)
            }
          >
            <PanelLeft />
          </IconButton>
          {chat && (
            <>
              <button
                className="identity"
                disabled={testing}
                onClick={() => setPanel("profile")}
              >
                <Portrait contact={chat} size={42} />
                <div>
                  <strong>{chat.name}</strong>
                  <small>
                    {run && !testing
                      ? "Simulation"
                      : chat.fictional
                        ? "Fictional"
                        : "Imported"}{" "}
                    · {chat.count} messages
                  </small>
                </div>
              </button>
              <div className="view-switch" role="group" aria-label="Workspace">
                <button
                  type="button"
                  aria-pressed={!testing}
                  onClick={() => setTesting(false)}
                >
                  {run ? "Run" : "Chat"}
                </button>
                <button
                  type="button"
                  aria-pressed={testing}
                  onClick={() => setTesting(true)}
                >
                  Backtest
                </button>
                <Indicator selected={testing ? "test" : "chat"} />
              </div>
              {!testing ? (
                <button
                  className="profiles-link"
                  aria-label="Profiles"
                  onClick={() => setPanel("profile")}
                >
                  <Users />
                  <span>Profiles</span>
                </button>
              ) : (
                <span className="profile-spacer" aria-hidden />
              )}
              {run && !testing && (
                <button
                  aria-label="New run"
                  className="new"
                  onClick={() => choose(id, "", current.data?.anchorId)}
                >
                  <Plus />
                  New run
                </button>
              )}
            </>
          )}
        </header>
        <ErrorLine
          error={error || current.notice || ""}
          onClear={error ? () => setError("") : undefined}
        />
        {testing && chat && (
          <Backtest
            key={chat.id + "-" + selection}
            chat={chat}
            change={updateJob}
            selection={selection}
            select={select}
          />
        )}
        {!id ? (
          <button className="loading" onClick={() => setPanel("import")}>
            Import a conversation
            <ArrowUpRight />
          </button>
        ) : !chat ? (
          <Loading />
        ) : run ? (
          testing ? null : current.data ? (
            <Arena
              key={run}
              run={current.data}
              contact={chat}
              play={play}
              working={working}
              onCancel={() => void play(runUrl(run) + "/cancel", {})}
              openRun={setRun}
            />
          ) : (
            !current.notice && <Loading />
          )
        ) : (
          <Compose
            hidden={testing}
            key={id}
            initialAnchor={anchor || undefined}
            contact={chat}
            styles={state.styles}
            play={play}
            working={working}
            saveStyles={async (styles) => {
              await api("/api/styles", "PUT", { styles });
              await index();
            }}
          />
        )}
      </main>
      {panel === "profile" && chat && (
        <Profiles
          trainingSpeaker={trainingSpeaker}
          setTrainingSpeaker={setTrainingSpeaker}
          chat={chat}
          close={close}
          refresh={refresh}
          deleted={() => {
            setConversation(undefined);
            choose("");
            void index();
          }}
        />
      )}
      {panel === "settings" && (
        <Modal title="Settings" onClose={close}>
          <div className="split">
            <span>Appearance</span>
            <button onClick={() => setDark(!dark)}>
              {dark ? <Moon /> : <Sun />}
              {dark ? "Dark" : "Light"}
            </button>
          </div>
          <div className="split">
            <span>Local model</span>
            <strong>{state.model}</strong>
          </div>
          <div className="split">
            <span>Memory</span>
            <strong>{state.memory}</strong>
          </div>
          <p className="privacy">
            <LockKeyhole />
            {state.persistent
              ? "Imported chats stay on this computer until deleted."
              : "Imported chats last for this server session."}
          </p>
          <p>
            Parallel simulates possible conversations. No message is sent.
            Generated replies may invent details.
          </p>
          <Credits />
        </Modal>
      )}
      {panel === "import" && (
        <Importer
          persistent={state.persistent}
          close={close}
          done={(id) => {
            setConversation(undefined);
            setRevision((v) => v + 1);
            choose(id);
            void index();
          }}
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
