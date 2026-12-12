import { ChevronDown } from "lucide-react";
import { type Conversation, type Branch, turnGroups } from "./model";

const traits = [
  "Warmth",
  "Directness",
  "Playfulness",
  "Expression",
  "Initiative",
  "Length",
];
const marker = "\nVoice adjustments · ";
const sample = "\nExample phrasing · ";
const levels = ["much less", "less", "usual", "more", "much more"];
export function unpack(value: string) {
  const [text, examples = ""] = value.split(sample, 2);
  const [description, settings = ""] = text.split(marker, 2);
  const scales = traits.map((label) => {
    const adjustment = settings
      .split(", ")
      .find((item) => item.startsWith(label + " "));
    const n = levels.indexOf(adjustment?.slice(label.length + 1) ?? "usual");
    return n < 0 ? 2 : n;
  });
  return { description, scales, examples };
}
export function pack({
  description,
  scales,
  examples,
}: ReturnType<typeof unpack>) {
  const changes = scales.flatMap((v, i) =>
    v === 2 ? [] : [traits[i] + " " + levels[v]],
  );
  return (
    description +
    (changes.length ? marker + changes.join(", ") : "") +
    (examples ? sample + examples : "")
  );
}
export function Voice({
  value,
  change,
  initial,
  caption,
  index,
}: {
  value: string;
  change: (s: string) => void;
  initial: boolean;
  caption: string;
  index: number;
}) {
  const settings = unpack(value);
  const { description, scales, examples } = settings;
  function set(delta: Partial<typeof settings>) {
    change(pack({ ...settings, ...delta }));
  }
  return (
    <div className="voice">
      <label className="field">
        <span>
          <span className={"index n" + index}>{index + 1}</span> {caption}
        </span>
        <textarea
          rows={3}
          autoFocus={initial}
          required
          maxLength={500}
          value={description}
          onChange={(e) => set({ description: e.target.value })}
        />
      </label>
      <details>
        <summary>
          Adjust voice <ChevronDown size={14} />
        </summary>
        {traits.map((trait, i) => (
          <label className="axis" key={trait}>
            <span>{trait}</span>
            <input
              type="range"
              min="0"
              max="4"
              value={scales[i]}
              aria-valuetext={levels[scales[i]]}
              onChange={(e) =>
                set({
                  scales: scales.map((v, j) => (j === i ? +e.target.value : v)),
                })
              }
            />
            <small>{levels[scales[i]]}</small>
          </label>
        ))}
        <label className="field">
          Examples of your own phrasing
          <textarea
            value={examples}
            placeholder="One example per line"
            maxLength={250}
            rows={2}
            onChange={(e) => set({ examples: e.target.value })}
          />
        </label>
      </details>
    </div>
  );
}

export function Sources({
  branch,
  contact,
}: {
  branch: Branch;
  contact: Conversation;
}) {
  const groups = turnGroups(branch).filter((m) => branch.evidence?.[m.turn]);
  if (!groups.length) return null;
  const byId = new Map(contact.messages.map((m) => [m.id, m]));
  return (
    <section className="sources">
      <h4>Memory used</h4>
      <small>
        Parallel retrieved these exchanges and sampled the speaker’s phrasing.
        They don’t explain every word it generated.
      </small>
      {groups.map((m) => {
        const trace = branch.evidence![m.turn];
        return (
          <details className="fold" key={m.turn}>
            <summary>
              <span className="excerpt">
                {m.turn} · {m.text}
              </span>
              <ChevronDown size={14} />
            </summary>
            <small>
              {m.speaker === "self" ? "Me" : contact.name} · {trace.mode} ·{" "}
              {trace.examples.length} similar exchanges
            </small>
            {trace.examples.map((ids, i) => (
              <blockquote key={i}>
                {ids.map((id) => {
                  const line = byId.get(id);
                  return line ? (
                    <div key={id}>
                      <small>
                        {line.speaker === "self" ? "Me" : contact.name}
                      </small>{" "}
                      {line.text}
                    </div>
                  ) : null;
                })}
              </blockquote>
            ))}
          </details>
        );
      })}
    </section>
  );
}
