"use strict";
const $ = (id) => document.getElementById(id);
const titles = ["Current", "Reserved", "Assertive"];
const labels = {
  scenario: "Scenario",
  opening: "Sam’s first text",
  user: "Jules · baseline profile",
  partner: "Sam · shared profile",
  s0: "Current · style",
  s1: "Reserved · style",
  s2: "Assertive · style",
};
let forks = false;
let defaults,
  config,
  ready = false,
  selected = 0,
  running = false,
  data,
  following = true;
function node(tag, value, cls) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (value !== undefined) n.textContent = value;
  return n;
}
function notice(text = "") {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}
function choose(index) {
  selected = index;
  [...$("tabs").children].forEach((b, i) => {
    b.setAttribute("aria-pressed", String(index === i));
    $("branches").children[i].classList.toggle("chosen", index === i);
  });
}
function mark(i) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 80 80");
  svg.setAttribute("aria-hidden", "true");
  for (let j = 0; j < 12; j++) {
    const p = document.createElementNS(svg.namespaceURI, "path");
    if (i === 0) p.setAttribute("d", "M40 5 C77 5 77 75 40 75 C3 75 3 5 40 5");
    if (i === 1)
      p.setAttribute("d", "M10 19 L40 5 L70 19 L70 61 L40 75 L10 61 Z");
    if (i === 2) p.setAttribute("d", "M40 3 L77 68 L3 68 Z");
    p.setAttribute(
      "transform",
      i === 0
        ? "rotate(" + j * 15 + " 40 40) translate(0 16) scale(1 .6)"
        : "translate(40 40) rotate(" +
            j * (i === 1 ? 4 : 6) +
            ") scale(" +
            (1 - j * 0.071) +
            ") translate(-40 -40)",
    );
    svg.append(p);
  }
  return svg;
}
function draw(start = false) {
  $("quote").textContent = "“" + config.opening + "”";
  $("scenario").textContent = config.scenario;
  $("branches").replaceChildren();
  $("tabs").replaceChildren();
  $("intro").hidden = start;
  $("track").hidden = !start;
  $("compare").disabled = true;
  $("scrub").max = 0;
  $("scrub").value = 0;
  $("at").textContent = "Turn 0";
  $("meta").textContent =
    "Fictional simulation · No messages sent · No history saved";
  titles.forEach((title, i) => {
    const tab = node("button", title, "c" + i);
    tab.onclick = () => choose(i);
    $("tabs").append(tab);
    const article = node("article", undefined, "c" + i);
    const header = node("div", undefined, "heading");
    const group = node("div");
    group.append(node("div", "Jules / 0" + (i + 1), "mono"), node("h3", title));
    header.append(mark(i), group);
    const body = node(
      "div",
      start ? undefined : config.styles[i],
      start ? "chat" : "copy",
    );
    body.id = "body" + i;
    if (start) {
      body.tabIndex = 0;
      body.setAttribute("aria-label", title + " transcript");
      body.setAttribute("role", "log");
    }
    const progress = node("div", undefined, "mono progress");
    const summary = node(
      "span",
      start ? "Generating…" : "Up to " + config.turns + " turns",
    );
    const bar = node("progress");
    bar.max = config.turns;
    bar.value = 0;
    bar.setAttribute("aria-label", title + " turns");
    progress.append(summary, bar);
    article.append(header, body, progress);
    $("branches").append(article);
  });
  choose(selected);
}
function showMessage(i, message) {
  const body = $("body" + i);
  const user = message.speaker === "Jules";
  const row = node("div", undefined, "msg" + (user ? " user" : ""));
  row.id = "b" + i + "m" + message.id;
  row.append(node("span", message.speaker), node("div", message.text));
  row.hidden = !following;
  body.append(row);
  $("scrub").max = Math.max(+$("scrub").max, message.id);
  if (following) {
    $("scrub").value = $("scrub").max;
    $("at").textContent = "Turn " + $("scrub").value;
    body.scrollTop = body.scrollHeight;
  }
}
function seek(turn) {
  following = turn === +$("scrub").max;
  $("scrub").value = turn;
  $("at").textContent = "Turn " + turn;
  for (const body of document.querySelectorAll(".chat")) {
    [...body.children].forEach((row, index) => {
      row.hidden = index >= turn;
      row.classList.remove("cited");
    });
    body.scrollTop = body.scrollHeight;
  }
}
$("scrub").oninput = () => seek(+$("scrub").value);
$("latest").onclick = () => seek(+$("scrub").max);
function receive(event) {
  if (event.type === "start") {
    config = event.config;
    data = {
      run: event.run,
      config,
      branches: titles.map((title) => ({ title, messages: [] })),
    };
    draw(true);
    $("launch").disabled = false;
    return;
  }
  if (!data || data.run !== event.run) return;
  const i = event.branch;
  const branch = data.branches[i];
  if (branch) {
    const el = $("branches").children[i];
    if (event.type === "message") {
      if (event.message.id !== branch.messages.length + 1) return;
      branch.messages.push(event.message);
      showMessage(i, event.message);
      el.querySelector("progress").value = event.message.id;
    }
    if (event.type === "complete") {
      branch.done = event.reason;
      if (event.receipt) receipts.set(branch, event.receipt);
    }
    if (event.type === "evaluation") branch.notes = event.result;
    if (event.type === "failure") branch.error = event.reason;
    const phase =
      branch.error ||
      (branch.notes ? "Reviewed" : branch.done ? "Comparing…" : "Live");
    el.querySelector(".progress span").textContent =
      phase + " · " + branch.messages.length + "/" + config.turns;
    if (data.branches.every((b) => b.done || b.error))
      $("status").textContent = "Checking evidence…";
  }
  if (event.type === "finish") {
    data.finish = event;
    if (forks) enableForks();
    $("status").textContent =
      event.state + " / " + (event.ms / 1000).toFixed(1) + "s";
    $("compare").disabled = !data.branches.some((b) => b.messages.length);
    if (event.state !== "completed") {
      data.branches.forEach((b, i) => {
        if (!b.error && !b.notes)
          $("branches").children[i].querySelector(
            ".progress span",
          ).textContent =
            (b.done ? "Transcript" : event.state) +
            " · " +
            b.messages.length +
            " turns";
      });
      if (event.state !== "cancelled")
        notice(
          "Some results are unavailable. Check the branch labels or rerun with shorter inputs.",
        );
    }
    $("meta").textContent =
      "Fictional · " +
      event.metrics.outputs +
      " generated tokens · No history saved";
  }
}
async function launch() {
  if (running) {
    $("launch").disabled = true;
    try {
      await send("/cancel", { run: data.run });
    } catch {
      notice("Stop request failed. Close this tab to disconnect.");
    }
    return;
  }
  notice();
  running = true;
  following = true;
  $("launch").disabled = true;
  $("edit").disabled = true;
  for (const b of document.querySelectorAll(".open-fork")) b.disabled = true;
  $("launch").textContent = "Stop";
  $("launch").classList.add("stop");
  $("status").textContent = "Generating…";
  try {
    await stream("/run", config, receive);
    if (!data?.finish) throw Error("Disconnected before this run finished.");
  } catch (error) {
    notice(error.message);
    if (data && !data.finish) {
      $("status").textContent = "Offline";
      document
        .querySelectorAll(".progress span")
        .forEach((n) => (n.textContent = "Disconnected"));
    }
  } finally {
    running = false;
    for (const b of document.querySelectorAll(".open-fork")) b.disabled = false;
    $("edit").disabled = false;
    $("launch").disabled = !ready;
    $("launch").classList.remove("stop");
    $("launch").textContent = data ? "Run again" : "Run simulation";
  }
}
function send(path, body) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
$("launch").onclick = launch;
$("compare").onclick = () => {
  $("matrix").replaceChildren();
  data.branches.forEach((b, i) => {
    const col = node("div", undefined, "c" + i);
    col.append(node("h3", b.title));
    if (!b.notes) col.append(node("p", b.error || "No comparison available."));
    for (const [key, [mid, note]] of Object.entries(b.notes || {})) {
      const button = node("button");
      button.append(
        node("span", key + " ↗ " + (mid ? "Turn " + mid : "Opening"), "mono"),
        document.createTextNode(note),
        node("small", "“" + b.messages[mid - 1].text + "”"),
      );
      button.onclick = () => {
        $("review").close();
        choose(i);
        seek(mid);
        const el = mid ? $("b" + i + "m" + mid) : $("quote");
        el.classList.add("cited");
        el.scrollIntoView({ block: "nearest" });
        el.tabIndex = -1;
        el.focus({ preventScroll: true });
      };
      col.append(button);
    }
    $("matrix").append(col);
  });
  const m = data.finish.metrics;
  $("stats").textContent =
    "Qwen3 4B · " +
    m.calls +
    " generations · " +
    m.inputs +
    " input tokens · " +
    m.outputs +
    " output tokens · " +
    m.errors +
    (m.errors === 1 ? " invalid response" : " invalid responses");
  $("review").showModal();
};
$("download").onclick = () => {
  download(data, "parallel-" + data.run.slice(0, 8));
};
function download(value, name) {
  const link = node("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  link.download = name + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function fill(values) {
  $("fields").replaceChildren();
  for (const [field, text] of Object.entries(labels)) {
    const label = node("label", text);
    const area = node("textarea");
    const index = /^s(\d)$/.exec(field);
    area.name = field;
    area.required = true;
    area.value = index ? values.styles[+index[1]] : values[field];
    area.maxLength = index ? 150 : 240;
    area.rows = 2;
    label.append(area);
    $("fields").append(label);
  }
  $("editor").elements.turns.value = values.turns;
}
$("reset").onclick = () => fill(defaults);
$("edit").onclick = () => {
  fill(config);
  $("setup").showModal();
};
document
  .querySelectorAll("[data-close]")
  .forEach((btn) => (btn.onclick = () => btn.closest("dialog").close()));
$("editor").onsubmit = (e) => {
  e.preventDefault();
  const fields = Object.fromEntries(new FormData(e.target));
  const { s0, s1, s2, turns, ...rest } = fields;
  for (const area of e.target.querySelectorAll("textarea")) {
    if (!area.value.trim()) {
      area.setCustomValidity("Add a fictional detail or restore defaults.");
      area.oninput = () => area.setCustomValidity("");
      area.reportValidity();
      return;
    }
  }
  config = { ...rest, turns: +turns, styles: [s0, s1, s2] };
  data = null;
  selected = 0;
  $("setup").close();
  notice();
  draw();
  $("launch").textContent = "Run simulation";
};
(async () => {
  try {
    ({ defaults, ready, forks } = await (await fetch("/config")).json());
    config = defaults;
    draw();
    $("backend").textContent = ready ? "Qwen3 4B · Local" : "Model unavailable";
    if (ready) $("backend").className += " ready";
    else
      notice(
        "Run ./setup.sh in the project directory, then restart the server.",
      );
    $("launch").disabled = !ready;
    $("edit").disabled = false;
  } catch {
    notice("Start the local server and refresh this page.");
  }
})();

// A new run releases the prior branch keys. Proofs stay out of the JSON export.
const receipts = new WeakMap(),
  alternatives = new WeakMap();
let branchIndex = 0,
  forkBusy = false,
  followFork = true;

async function stream(path, body, consume) {
  const response = await send(path, body);
  if (!response.ok) throw Error(await response.json());
  let buffer = "";
  for await (const block of response.body.pipeThrough(
    new TextDecoderStream(),
  )) {
    const lines = (buffer + block).split("\n");
    buffer = lines.pop();
    for (const line of lines) if (line) consume(JSON.parse(line));
  }
}
function enableForks() {
  data.branches.forEach((branch, i) => {
    if (!receipts.has(branch)) return;
    const button = node("button", "Fork", "open-fork");
    button.id = "fork-" + i;
    button.title = "Continue from a turn in " + branch.title;
    button.onclick = () => openFork(i);
    $("branches").children[i].querySelector(".heading").append(button);
    branch.messages.slice(0, -1).forEach((msg) => {
      const bubble = $("b" + i + "m" + msg.id).querySelector("div");
      bubble.title = "Fork after turn " + msg.id;
      bubble.classList.add("forkable");
      bubble.onclick = () => openFork(i, msg.id);
    });
  });
}
const original = () => data.branches[branchIndex];
const alternative = () => alternatives.get(original());
function forkError(msg = "") {
  $("fork-error").hidden = !msg;
  $("fork-error").textContent = msg;
}
function openFork(i, turn) {
  if (running || forkBusy) return;
  branchIndex = i;
  forkError();
  $("fork").className = "c" + i;
  $("fork-tag").textContent = original().title + " / Fictional";
  if (turn === undefined && alternative()) {
    forkResult();
  } else {
    editFork(
      turn ??
        (+$("scrub").value < original().messages.length
          ? +$("scrub").value
          : Math.max(0, original().messages.length - 2)),
    );
  }
  $("fork").showModal();
  $("fork").scrollTop = 0;
}
function context(turn) {
  const m = original().messages[turn - 1];
  return (
    (m ? "turn " + turn + " · " + m.speaker : "opening · Sam") +
    "   “" +
    (m?.text || data.config.opening) +
    "”"
  );
}
function showCut() {
  const turn = +$("cut").value;
  const remaining = data.config.turns - turn;
  $("context").textContent = context(turn);
  $("next-style").disabled = turn % 2 === 1 && remaining === 1;
  $("budget").textContent =
    (turn % 2 ? "Sam" : "Jules") +
    " replies next. Up to " +
    remaining +
    " new " +
    (remaining === 1 ? "turn" : "turns") +
    " and one review. " +
    ($("next-style").disabled
      ? "Only Sam has a turn left. Edit the scenario or choose an earlier turn. "
      : "") +
    (alternative()
      ? "Replaces the previous fork for this style."
      : "This fork stays in this tab.");
}
$("cut").onchange = showCut;
function settingsForFork(usePrevious) {
  const saved = usePrevious ? alternative() : null;
  $("next-scenario").value = saved?.scenario || data.config.scenario;
  $("next-style").value = saved?.style || data.config.styles[branchIndex];
}
function editFork(turn) {
  forkError();
  $("fork-editor").hidden = false;
  $("fork-result").hidden = true;
  $("fork-title").textContent = "Try another path";
  $("cut").replaceChildren();
  original().messages.forEach((m, n) => {
    const label = n
      ? "Turn " + n + " · " + original().messages[n - 1].speaker
      : "Opening only";
    $("cut").add(new Option(label, n));
  });
  $("cut").value = turn;
  settingsForFork(true);
  showCut();
}
$("restore-fork").onclick = () => settingsForFork(false);
$("again").onclick = () => editFork(alternative().turn);
$("fork-close").onclick = async () => {
  if (!forkBusy) {
    $("fork").close();
    return;
  }
  $("fork-close").disabled = true;
  try {
    await send("/cancel", { run: alternative().run });
  } catch {
    forkError("Could not reach the model. Close this tab to disconnect.");
  }
};
$("fork").oncancel = (e) => {
  if (forkBusy) {
    e.preventDefault();
    $("fork-close").click();
  }
};
function busy(value) {
  forkBusy = value;
  $("fork-close").textContent = value ? "Stop" : "Close";
  $("fork-close").disabled = value;
  $("again").disabled = value;
  $("fork-export").disabled = value;
  $("fork-editor").querySelector(".primary").disabled = value;
}
$("fork-editor").onsubmit = async (e) => {
  e.preventDefault();
  if (forkBusy) return;
  const src = original();
  const request = {
    branch: branchIndex,
    parent: data.run,
    config: data.config,
    messages: src.messages,
    receipt: receipts.get(src),
    turn: +$("cut").value,
    scenario: $("next-scenario").value.trim(),
    style: $("next-style").value.trim(),
  };
  if (!request.scenario || !request.style)
    return forkError("Enter a fictional scenario and communication style.");
  forkError();
  busy(true);
  let fork;
  try {
    await stream("/fork", request, (event) => {
      if (
        event.type === "start" &&
        event.fork?.parent === data.run &&
        event.fork?.branch === branchIndex
      ) {
        fork = {
          ...event.fork,
          run: event.run,
          scenario: event.config.scenario,
          style: event.config.styles[branchIndex],
          messages: src.messages.slice(0, event.fork.turn),
          budget: event.max_calls,
        };
        alternatives.set(src, fork);
        $("fork-" + branchIndex).textContent = "View fork";
        $("fork-close").disabled = false;
        forkResult();
      }
      if (!fork || event.run !== fork.run) return;
      if (
        event.type === "message" &&
        event.branch === branchIndex &&
        event.message.id === fork.messages.length + 1
      ) {
        fork.messages.push(event.message);
        if (followFork) renderPair(fork.messages.length);
      }
      if (event.type === "complete")
        $("fork-status").textContent = "Reviewing the new transcript…";
      if (event.type === "evaluation") fork.notes = event.result;
      if (event.type === "failure") fork.error = event.reason;
      if (event.type === "finish") {
        fork.finish = event;
        renderPair(
          followFork
            ? Math.max(fork.messages.length, src.messages.length)
            : +$("replay").value,
        );
      }
    });
    if (!fork?.finish)
      throw Error("Disconnected. Any received turns are still available.");
  } catch (err) {
    if (fork) {
      fork.error = "Disconnected";
      renderPair(fork.messages.length);
    }
    forkError(err.message);
  } finally {
    busy(false);
  }
};
function forkResult() {
  const f = alternative();
  followFork = true;
  $("fork-editor").hidden = true;
  $("fork-result").hidden = false;
  $("fork").scrollTop = 0;
  $("fork-title").textContent = "Two paths";
  $("shared").textContent = "Shared through " + context(f.turn);
  const changed = f.scenario !== data.config.scenario;
  $("old-style").textContent =
    data.config.styles[branchIndex] +
    (changed ? " · " + data.config.scenario : "");
  $("new-style").textContent = f.style + (changed ? " · " + f.scenario : "");
  renderPair(
    f.finish
      ? Math.max(f.messages.length, original().messages.length)
      : f.messages.length,
  );
}
function renderPair(turn) {
  const src = original(),
    f = alternative(),
    box = $("difference");
  const max =
    f.finish?.state === "completed"
      ? Math.max(f.messages.length, src.messages.length)
      : f.messages.length;
  turn = Math.min(max, turn);
  const min = Math.min(f.turn + 1, max);
  $("replay").min = min;
  $("replay").max = max;
  $("replay").value = turn;
  $("playback").hidden = max <= min;
  $("replay-label").textContent = "Turn " + turn;
  box.replaceChildren();
  let changed = 0;
  for (let n = f.turn + 1; n <= turn; n++) {
    const prev = src.messages[n - 1],
      next = f.messages[n - 1];
    const same = prev?.text === next?.text;
    if (!same) changed++;
    const row = node("div", undefined, "paired");
    const label = node(
      "div",
      (prev || next).speaker +
        " / " +
        n +
        " · " +
        (same
          ? "Same wording"
          : !prev
            ? "Fork only"
            : !next
              ? "Original only"
              : "Changed"),
      "mono",
    );
    row.append(
      label,
      node("div", prev?.text || "No turn"),
      node("div", next?.text || "No turn", same ? "" : "changed"),
    );
    box.append(row);
  }
  box.scrollTop = box.scrollHeight;
  $("fork-status").textContent = f.finish
    ? (f.error || f.finish.state) +
      " · " +
      changed +
      " of " +
      (turn - f.turn) +
      " visible turns differ · " +
      f.finish.metrics.calls +
      " generations · " +
      (f.finish.ms / 1000).toFixed(1) +
      "s"
    : f.error || "Generating on this Mac…";
}
$("replay").oninput = () => {
  followFork = $("replay").value === $("replay").max;
  renderPair(+$("replay").value);
};
$("end").onclick = () => {
  followFork = true;
  renderPair(+$("replay").max);
};
$("fork-export").onclick = () => {
  download(
    {
      parent: data.run,
      config: data.config,
      original: original(),
      fork: alternative(),
    },
    "parallel-pair-" + alternative().run.slice(0, 8),
  );
};
