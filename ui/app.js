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
    if (event.type === "complete") branch.done = event.reason;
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
  $("launch").textContent = "Stop";
  $("launch").classList.add("stop");
  $("status").textContent = "Generating…";
  try {
    const response = await send("/run", config);
    if (!response.ok) throw Error(await response.json());
    let buffer = "";
    for await (const block of response.body.pipeThrough(
      new TextDecoderStream(),
    )) {
      const lines = (buffer + block).split("\n");
      buffer = lines.pop();
      for (const line of lines) if (line) receive(JSON.parse(line));
    }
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
    " invalid responses";
  $("review").showModal();
};
$("download").onclick = () => {
  const link = node("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  link.download = "parallel-" + data.run.slice(0, 8) + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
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
    ({ defaults, ready } = await (await fetch("/config")).json());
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
