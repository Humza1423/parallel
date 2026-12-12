// Browser-only measurements. Return line ranges and numbers, never the text.
// All wording eligible for application comes from the finite lists below.
export const LIMIT = 12000;
const MAX_LINES = 160;
const MAX_MESSAGES = 100;
const MAX_MESSAGE = 600;
const columns = ["Me", "Partner"];
const lengthPhrases = [
  "Keep it brief.",
  "Use one full sentence.",
  "Allow two sentences.",
];
const questionPhrases = [
  "Ask sparingly.",
  "Ask an occasional question.",
  "Ask what they prefer.",
];

function count(message) {
  const body = message
    .replace(/(?:https?:\/\/|www\.)[^\s]+/giu, " ")
    .replace(/[^\s@]*@[^\s@]+/gu, " ")
    .replace(/(?:\+?\d[ ().–-]*){7,}/gu, " ");
  return {
    words: body.match(/[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu)?.length ?? 0,
    question: /[?？]/u.test(body),
  };
}

function group(rows, speaker) {
  const own = rows.filter((r) => r.side === speaker);
  if (own.length < 2)
    throw Error("Include at least two messages from each speaker.");
  const words = own.reduce((n, r) => n + r.words, 0);
  const questions = own.filter((r) => r.question).length;
  const mean = words / own.length;
  return {
    total: own.length,
    words,
    questions,
    mean: Math.round(mean * 10) / 10,
    length: mean <= 5 ? 0 : mean <= 12 ? 1 : 2,
    frequency: !questions ? 0 : questions * 2 < own.length ? 1 : 2,
  };
}

export function measure(input, consent) {
  if (consent !== true) throw Error("Confirm permission before measuring.");
  if (typeof input !== "string" || input.length > LIMIT)
    throw Error("Use up to 12,000 characters.");
  if (
    /[\p{Cc}]/u.test(input.replace(/[\n\r\t]/gu, "")) ||
    /[\u2028\u2029\u202a-\u202e\u2066-\u2069\ufffd]/u.test(input)
  )
    throw Error("Use plain text without control characters.");
  const lines = input.replace(/\r\n?/g, "\n").split("\n");
  if (lines.length > MAX_LINES) throw Error("Use up to 160 lines.");
  const rows = [];
  let current;
  function finish() {
    if (!current) return;
    const { side, first, last, text } = current;
    if (text.length > MAX_MESSAGE)
      throw Error(`Line ${first} starts a message longer than 600 characters.`);
    const { words, question } = count(text);
    if (!words && !question)
      throw Error(
        `Line ${first} has no countable words or question. Remove that message.`,
      );
    rows.push({ side, first, last, words, question });
    current = null;
  }
  for (const [index, line] of lines.entries()) {
    const number = index + 1;
    if (!line.trim()) {
      finish();
      continue;
    }
    const match = /^(Me|Partner):[ \t]+(\S.*)$/u.exec(line);
    if (match) {
      finish();
      if (rows.length >= MAX_MESSAGES) throw Error("Use up to 100 messages.");
      current = {
        side: columns.indexOf(match[1]),
        first: number,
        last: number,
        text: match[2],
      };
    } else if (
      current &&
      /^(?:  |\t)/.test(line) &&
      !/^[^:]{1,40}:/.test(line.trimStart())
    ) {
      current.text += "\n" + line.trim();
      current.last = number;
    } else {
      throw Error(
        `Line ${number} needs Me: or Partner: followed by a space and text. Indent continuations by two spaces.`,
      );
    }
  }
  finish();
  return { rows, sides: [group(rows, 0), group(rows, 1)] };
}

export function phrase(length, frequency) {
  if (![length, frequency].every((v) => Number.isInteger(v) && v >= 0 && v < 3))
    throw Error("Choose a length and question pattern.");
  return lengthPhrases[length] + " " + questionPhrases[frequency];
}

export function edit(previousPartner, warmChoice, partnerChoice) {
  const result = {};
  if (warmChoice) result.s0 = "Answer warmly. " + phrase(...warmChoice);
  if (partnerChoice) {
    let base = previousPartner;
    for (const l of lengthPhrases) {
      for (const q of questionPhrases) {
        const suffix = "\n" + l + " " + q;
        if (base.endsWith(suffix)) base = base.slice(0, -suffix.length);
      }
    }
    result.partner = base + "\n" + phrase(...partnerChoice);
    if (result.partner.length > 240)
      throw Error(
        "The partner profile is too long to append this style. Uncheck Partner or shorten the profile first.",
      );
  }
  if (!warmChoice && !partnerChoice) throw Error("Select at least one style.");
  return result;
}

const $ = (id) => document.getElementById(id);
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

const example = `Me: Any room for one more song?
Partner: Absolutely.
Me: Something quiet?
Partner: The soft one.
Me: Let's play it.
  Just once.
Partner: Deal.
Me: Ready?
Partner: Almost.
Me: Here goes.
Partner: Perfect.`;

function destroyText() {
  const old = $("sample");
  old.value = "";
  const clean = old.cloneNode(false);
  clean.disabled = true;
  old.replaceWith(clean);
  $("size").textContent = "";
  $("permission").checked = false;
  $("writing-input").hidden = true;
}

function clear() {
  destroyText();
  $("writing-source").hidden = false;
  $("writing-review").hidden = true;
  $("writing-title").textContent = "Writing style";
  $("writing-error").textContent = "";
  $("uncertainty").textContent = "";
  $("source-counts").replaceChildren();
  $("line-evidence").open = false;
  $("tendencies").replaceChildren();
  $("writing").scrollTop = 0;
}

function toggleInput() {
  if (!$("permission").checked) {
    clear();
    return;
  }
  $("writing-input").hidden = false;
  const input = $("sample");
  input.disabled = false;
  const update = () => {
    $("size").textContent =
      input.value.length.toLocaleString("en-US") + " / 12,000";
    $("writing-error").textContent = "";
    if (input.value.length > LIMIT) {
      input.value = "";
      $("size").textContent = "0 / 12,000";
      $("writing-error").textContent =
        "Over 12,000 characters. Text cleared. Paste a shorter excerpt.";
    }
  };
  input.oninput = update;
  input.ondrop = (e) => e.preventDefault();
  update();
}

function selector(options, index, label) {
  const menu = element("select");
  menu.setAttribute("aria-label", label);
  for (const word of options) menu.append(element("option", word));
  menu.selectedIndex = index;
  return menu;
}

function side(aggregate, i) {
  const { total, mean, words, questions, length, frequency } = aggregate;
  const title = columns[i];
  const panel = element("section");
  const top = element("div", null, "dialoghead");
  top.append(
    element("h3", title),
    element("span", total + " messages", "mono"),
  );
  panel.append(top);
  const metrics = element("div", null, "measures");
  metrics.append(
    element("strong", mean),
    element("span", "words/message"),
    element("strong", questions + "/" + total),
    element("span", "with a question"),
  );
  panel.append(metrics);
  const size = selector(
    ["Brief", "Medium", "Longer"],
    length,
    title + " length",
  );
  const ask = selector(
    ["Rarely", "Sometimes", "Often"],
    frequency,
    title + " questions",
  );
  const menus = element("div", null, "patterns");
  menus.append(size, ask);
  const hint = element("p");
  const select = element("input");
  select.type = "checkbox";
  select.autocomplete = "off";
  const apply = element("label", null, "allow");
  apply.append(
    select,
    i ? "Append to partner profile" : "Replace Warm for Jules",
  );
  function update() {
    hint.textContent =
      (i ? "" : "Answer warmly. ") +
      phrase(size.selectedIndex, ask.selectedIndex);
  }
  size.onchange = ask.onchange = update;
  update();
  panel.title = words + " total counted words";
  panel.append(menus, hint, apply);
  return panel;
}

function showResults({ rows, sides }) {
  destroyText();
  $("writing-source").hidden = true;
  $("writing-review").hidden = false;
  $("writing-title").textContent = "Style review";
  $("uncertainty").textContent =
    "Source text cleared. " +
    (sides.some((s) => s.total < 5)
      ? "Small sample. These patterns may change with more messages."
      : "This excerpt reflects one conversation. Other settings may differ.");
  $("tendencies").replaceChildren(...sides.map(side));
  const box = $("source-counts");
  box.append(
    element(
      "p",
      "Counts exclude likely links, email, handles and phone numbers. The question count uses messages containing a question mark.",
    ),
  );
  const table = element("table");
  const head = element("tr");
  for (const column of ["Line", "Speaker", "Words", "Question"])
    head.append(element("th", column));
  table.append(head);
  for (const item of rows) {
    const line =
      item.first === item.last ? item.first : item.first + "–" + item.last;
    const tr = element("tr");
    for (const value of [
      line,
      columns[item.side],
      item.words,
      item.question ? "Yes" : "—",
    ])
      tr.append(element("td", value));
    table.append(tr);
  }
  box.append(table);
  $("writing").scrollTop = 0;
  $("writing-title").focus({ preventScroll: true });
}

function selected(section) {
  if (!section.querySelector("input").checked) return null;
  return [...section.querySelectorAll("select")].map(
    (menu) => menu.selectedIndex,
  );
}

export function start(form) {
  const ui = $("writing");
  clear();
  $("permission").onchange = toggleInput;
  $("example").onclick = () => {
    if (!$("permission").checked) return;
    $("sample").value = example;
    $("sample").oninput();
  };
  $("measure").onclick = () => {
    try {
      const counts = measure($("sample").value, $("permission").checked);
      $("writing-error").textContent = "";
      showResults(counts);
    } catch (error) {
      $("writing-error").textContent = error.message;
    }
  };
  $("restart-writing").onclick = () => {
    clear();
    $("permission").focus();
  };
  $("discard").onclick = () => ui.close();
  $("apply-writing").onclick = () => {
    if ($("writing-review").hidden) return;
    try {
      const [jules, partner] = [...$("tendencies").children].map(selected);
      const patch = edit(form.elements.partner.value, jules, partner);
      for (const [field, value] of Object.entries(patch)) {
        form.elements[field].value = value;
        form.elements[field].classList.add("adjusted");
        form.elements[field].setCustomValidity("");
      }
      ui.close();
      $("calibration-note").textContent =
        "Style edits added. Review the fields before applying.";
      form.elements[jules ? "s0" : "partner"].focus();
    } catch (error) {
      $("writing-error").textContent = error.message;
    }
  };
  ui.onclose = clear;
  ui.showModal();
}

// Clear even if the browser places the document in its back/forward cache.
if (typeof window !== "undefined")
  window.addEventListener("pagehide", () => {
    if ($("writing").open) {
      clear();
      $("writing").close();
    }
  });
