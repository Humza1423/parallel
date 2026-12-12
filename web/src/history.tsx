import { useState, useLayoutEffect, useRef, type ReactNode } from "react";
import {
  ArrowDown,
  Check,
  ChevronDown,
  ChevronUp,
  CornerDownRight,
  Search,
  X,
} from "lucide-react";
import { type Conversation, type Line, when } from "./model";
import { IconButton } from "./ui";

export function Bubbles({ text }: { text: string }) {
  return (
    <>
      {text
        .split(/\r?\n/)
        .filter((line) => line.trim())
        .map((line, i) => (
          <span className="bubble" key={i}>
            {line}
          </span>
        ))}
    </>
  );
}
export function History({
  contact,
  anchor,
  onSelect,
  compact = false,
}: {
  contact: Conversation;
  anchor?: Line;
  onSelect: (id: string) => void;
  compact?: boolean;
}) {
  const [limit, setLimit] = useState(100);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [away, setAway] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const selected = useRef<HTMLButtonElement>(null);
  const anchorIndex = contact.messages.findIndex((m) => m.id === anchor?.id);
  const search = query.trim().toLocaleLowerCase();
  const index = search
    ? contact.messages.filter((m) =>
        m.text.toLocaleLowerCase().includes(search),
      )
    : contact.messages;
  const rows = index.slice(-limit);
  const near = anchorIndex >= contact.messages.length - 1;
  const base = index.length - rows.length;
  function center() {
    const el = selected.current,
      outer = list.current;
    if (!outer) return;
    if (el && !near)
      outer.scrollTop =
        el.offsetTop - outer.clientHeight / 2 + el.offsetHeight / 2;
    else outer.scrollTop = outer.scrollHeight;
  }
  useLayoutEffect(() => {
    const target = list.current!;
    const observer = new ResizeObserver(() => {
      if (pinned.current && near) target.scrollTop = target.scrollHeight;
    });
    observer.observe(target);
    observer.observe(target.firstElementChild!);
    return () => observer.disconnect();
  }, [near]);
  useLayoutEffect(() => {
    center();
  }, [contact.id, compact, search]);
  useLayoutEffect(() => {
    if (!search && !near && !selected.current && anchor) {
      setLimit(Math.max(limit, contact.messages.length - anchorIndex + 20));
      requestAnimationFrame(center);
    }
  }, [anchor?.id]);
  function more() {
    const offset = list.current!.scrollHeight - list.current!.scrollTop;
    setLimit((v) => v + 100);
    requestAnimationFrame(() => {
      if (list.current)
        list.current.scrollTop = list.current.scrollHeight - offset;
    });
  }
  function latest() {
    setQuery("");
    setSearching(false);
    if (contact.messages.length) onSelect(contact.messages.at(-1)!.id);
    requestAnimationFrame(() => {
      if (list.current) list.current.scrollTop = list.current.scrollHeight;
    });
  }
  return (
    <section
      className={"history" + (compact ? " mini" : "")}
      aria-label="Shared history"
    >
      {searching ? (
        <div className="find">
          <Search />
          <input
            type="search"
            placeholder="Find a message"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setQuery("");
                setSearching(false);
              }
            }}
          />
          <small>{index.length} found</small>
          <IconButton
            label="Close search"
            onClick={() => {
              setQuery("");
              setSearching(false);
            }}
          >
            <X />
          </IconButton>
        </div>
      ) : (
        <IconButton
          label="Find a message"
          className="find-trigger"
          onClick={() => setSearching(true)}
        >
          <Search />
        </IconButton>
      )}
      <div
        ref={list}
        className="scroll history-scroll"
        onScroll={(e) => {
          const v = e.currentTarget;
          pinned.current = v.scrollHeight - v.scrollTop - v.clientHeight < 20;
          setAway(!pinned.current);
        }}
      >
        <div className="history-inner">
          {base > 0 && (
            <button type="button" className="more" onClick={more}>
              <ChevronUp size={15} />
              Earlier messages
            </button>
          )}
          {!rows.length && <p className="dim">No messages found</p>}
          {rows.map((m, i) => {
            const chosen = m.id === anchor?.id;
            const self = m.speaker === "self";
            const date = when(m.timestamp),
              prev = rows[i - 1];
            const split = date && (!prev || date !== when(prev.timestamp));
            const later = !search && i + base > anchorIndex;
            return (
              <div
                key={m.id}
                className={"source-row" + (later ? " later" : "")}
              >
                {split && <div className="date">{date}</div>}
                <button
                  type="button"
                  aria-pressed={chosen}
                  title="Start after this message"
                  ref={chosen ? selected : undefined}
                  className={
                    "message source-message " +
                    (self ? "self" : "partner") +
                    (chosen ? " anchored" : "")
                  }
                  onClick={() => {
                    onSelect(m.id);
                    if (searching) {
                      setQuery("");
                      setSearching(false);
                      requestAnimationFrame(() => {
                        if (selected.current)
                          selected.current.scrollIntoView({ block: "center" });
                      });
                    }
                  }}
                >
                  <Bubbles text={m.text} />
                  <span className="pin">
                    {chosen ? (
                      <Check size={13} />
                    ) : (
                      <CornerDownRight size={14} />
                    )}
                  </span>
                  <time>{when(m.timestamp, true)}</time>
                </button>
              </div>
            );
          })}
        </div>
      </div>
      {(away || !near) && (
        <button type="button" className="go-latest" onClick={latest}>
          <ArrowDown size={14} />
          Latest
        </button>
      )}
    </section>
  );
}

export function Anchor({
  contact,
  anchor,
  children,
}: {
  contact: Conversation;
  anchor?: Line;
  children?: ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  const anchorIndex = contact.messages.findIndex((m) => m.id === anchor?.id);
  const prefix = contact.messages.slice(0, anchorIndex + 1);
  const [page, setPage] = useState(50);
  const scroll = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [expanded]);
  if (!anchor) return null;
  return (
    <section className="anchorbar">
      <button onClick={() => setExpanded((v) => !v)} aria-expanded={expanded}>
        <span className="anchor-who">
          {anchor.speaker === "self" ? "You" : contact.name}
        </span>
        <span className="excerpt">{anchor.text}</span>
        {expanded ? <ChevronUp /> : <ChevronDown />}
      </button>
      {children}
      {expanded && (
        <div className="past scroll" ref={scroll}>
          {prefix.length > page && (
            <button
              type="button"
              className="more"
              onClick={() => {
                const e = scroll.current!,
                  v = e.scrollHeight;
                setPage((n) => n + 50);
                requestAnimationFrame(() => {
                  e.scrollTop = e.scrollHeight - v;
                });
              }}
            >
              Earlier messages
            </button>
          )}
          {prefix.slice(-page).map((m) => (
            <div className={"message " + m.speaker} key={m.id}>
              <Bubbles text={m.text} />
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
