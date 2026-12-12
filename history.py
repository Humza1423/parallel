"""Offline Instagram export reader and evidence-backed, per-prefix memory.

Nothing here writes archive data, opens URLs, or shares transcript caches. The
caller selects one thread, assigns speakers and supplies an allowed prefix.
"""

import copy
import hashlib
import io
import json
import math
import re
import stat
import threading
import unicodedata
import zipfile
import zlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

MAX_ARCHIVE = 32 * 1024**2
MAX_EXPANDED = 64 * 1024**2
MAX_MESSAGES = 100_000
MAX_FILES = 256
MAX_THREADS = 512
MAX_TEXT = 32_768
_END = 253402300800000
_PAGE = re.compile(r"(?:messages?|thread)(?:[_-](\d+))?\.json$", re.I)
_MEDIA = {
    "photos": "photo",
    "videos": "video",
    "audio_files": "audio",
    "gifs": "gif",
    "sticker": "sticker",
    "share": "share",
    "files": "file",
    "link": "link",
    "video_call": "call",
}
_CONT = "[\x80-\xbf€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ]"
_BAD_UTF8 = re.compile(
    f"[\xc2-\xdf]{_CONT}|[\xe0-\xef]{_CONT}{{2}}|[\xf0-\xf4]{_CONT}{{3}}"
)


def _repair(match):
    """Undo byte-by-byte Latin-1 or Windows-1252 export damage locally."""
    try:
        return bytes(
            ord(ch) if ord(ch) < 256 else ch.encode("cp1252")[0] for ch in match[0]
        ).decode("utf-8")
    except UnicodeError:
        return match[0]


def _text(value, size=256):
    if not isinstance(value, str) or len(value) > size or "\x00" in value:
        raise ValueError("Invalid or oversized text field in this export.")
    value.encode("utf-8")
    for _ in range(2):
        fixed = _BAD_UTF8.sub(_repair, value)
        if fixed == value:
            break
        value = fixed
    return unicodedata.normalize("NFC", value)


def _key(*fields):
    return hashlib.blake2b(
        json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode(),
        digest_size=16,
    ).hexdigest()


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON fields in this export.")
    return obj


def _bad_number(_):
    raise ValueError("Invalid number in this export.")


def _payloads(raw):
    if not raw.startswith(b"PK"):
        yield "", raw
        return
    # Bound central directory expansion before constructing ZipInfo objects.
    end = raw.rfind(b"PK\x05\x06", max(0, len(raw) - 65557))
    if (
        end < 0
        or end + 22 > len(raw)
        or int.from_bytes(raw[end + 10 : end + 12], "little") > 4096
    ):
        raise ValueError("Invalid ZIP or too many files in the archive.")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.filelist) > 4096:
            raise ValueError("Too many entries in the ZIP.")
        paths = set()
        candidates = []
        for info in archive.infolist():
            name = info.orig_filename
            if (
                name.startswith("/")
                or ".." in name.split("/")
                or "\\" in name
                or "\0" in name
                or re.match(r"^[a-z]:", name, re.I)
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                raise ValueError("Unsafe path or symlink in the ZIP.")
            if not name.lower().endswith(".json") or name.startswith("__MACOSX/"):
                continue
            if name in paths:
                raise ValueError("Ambiguous duplicate file in the ZIP.")
            paths.add(name)
            folder, _, base = name.rpartition("/")
            match = _PAGE.fullmatch(base)
            candidates.append(
                (bool(match), folder, int(match[1] or 0) if match else 0, info)
            )
        pages = [item for item in candidates if item[0]] or candidates
        if not pages or len(pages) > MAX_FILES:
            raise ValueError("Choose a ZIP containing 1–256 message JSON files.")
        if sum(item[-1].file_size for item in pages) > MAX_EXPANDED:
            raise ValueError("Expanded message JSON exceeds 64 MiB.")
        # Instagram orders pages newest first. Read old pages first, retaining
        # original order within equal-time groups.
        left = MAX_EXPANDED
        for _, folder, _, info in sorted(
            pages, key=lambda item: (item[1], -item[2], item[3].filename)
        ):
            if (
                info.flag_bits & 1
                or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or info.file_size > max(info.compress_size * 300, 1024**2)
            ):
                raise ValueError(
                    "Encrypted, unsupported or excessively compressed JSON."
                )
            with archive.open(info) as src:
                data = src.read(left + 1)
            if len(data) != info.file_size or len(data) > left:
                raise ValueError("Unexpected expanded file size.")
            left -= len(data)
            yield folder, data


def _timestamp(value):
    if type(value) is not int or not 0 <= value < _END:
        raise ValueError("Expected a valid millisecond timestamp.")
    return value


def _platform_id(value):
    if type(value) is int:
        value = str(value)
    if value is None:
        return ""
    return _text(value, 512)


def _message(row, key, counts):
    if not isinstance(row, dict):
        raise ValueError("Expected an Instagram message object.")
    sender = _text(row.get("sender_name")).strip()
    if not sender:
        raise ValueError("A message has no sender.")
    stamp = _timestamp(row.get("timestamp_ms"))
    media = next((kind for field, kind in _MEDIA.items() if row.get(field)), None)
    text = _text(row.get("content") if row.get("content") is not None else "", MAX_TEXT)
    if row.get("is_unsent") or row.get("is_deleted"):
        media, text = "unavailable", ""
    if not text.strip():
        media = media or "unavailable"
        text = "[" + media.capitalize() + "]"
    external = _platform_id(row.get("message_id", row.get("id")))
    if external:
        mid = _key(key, "remote", external)
    else:
        fingerprint = _key(key, sender, stamp, text, media)
        mid = _key(fingerprint, counts[fingerprint])
        counts[fingerprint] += 1
    msg = {"id": mid, "sender": sender, "timestamp": stamp, "text": text}
    if media:
        msg["attachmentType"] = media
    reactions = row.get("reactions") or []
    if not isinstance(reactions, list) or len(reactions) > 256:
        raise ValueError("Invalid reaction list.")
    if reactions:
        msg["reactions"] = []
        for entry in reactions:
            if not isinstance(entry, dict):
                raise ValueError("Invalid reaction.")
            msg["reactions"].append(
                {
                    "actor": _text(entry.get("actor", "")),
                    "reaction": _text(entry.get("reaction", ""), 64),
                }
            )
    reply = row.get(
        "reply_to_message_id",
        row.get("reply_to_message", row.get("replied_to_message", row.get("reply_to"))),
    )
    if isinstance(reply, dict):
        reply = reply.get("message_id", reply.get("id"))
    ref = _platform_id(reply)
    if ref:
        msg["replyTo"] = _key(key, "remote", ref)
    return msg


def merge_messages(existing, incoming):
    """An identical reimport replaces metadata; repeated equal sends retain IDs."""
    by_id = {}
    for rows in (existing, incoming):
        for row in rows:
            by_id[row["id"]] = row
            if len(by_id) > MAX_MESSAGES:
                raise ValueError("Select no more than 100,000 messages.")
    return sorted(by_id.values(), key=lambda m: m["timestamp"])


def parse_archive(raw: bytes) -> list[dict]:
    """Read a JSON page or ZIP in memory. Return one ordered result per thread."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_ARCHIVE:
        raise ValueError("Use a nonempty JSON or ZIP export up to 32 MiB.")
    threads = {}
    counts = Counter()
    total = 0
    try:
        for folder, data in _payloads(raw):
            # Reject pathologically dense JSON before allocating a full Python tree.
            if data.count(b",") + data.count(b"[") + data.count(b"{") > 2_000_000:
                raise ValueError("Too many fields in the export.")
            doc = json.loads(
                data.decode("utf-8-sig"),
                object_pairs_hook=_object,
                parse_constant=_bad_number,
            )
            documents = doc if isinstance(doc, list) else [doc]
            for thread in documents:
                if not isinstance(thread, dict) or not isinstance(
                    thread.get("messages"), list
                ):
                    raise ValueError("Expected Instagram JSON with a messages array.")
                rows = thread["messages"]
                total += len(rows)
                if total > MAX_MESSAGES:
                    raise ValueError("Select no more than 100,000 messages.")
                people = thread.get("participants", [])
                if not isinstance(people, list) or len(people) > 256:
                    raise ValueError("Invalid participant list.")
                people = list(
                    dict.fromkeys(
                        _text(p.get("name") if isinstance(p, dict) else p).strip()
                        for p in people
                    )
                )
                if not people:
                    people = list(
                        dict.fromkeys(
                            _text(r.get("sender_name")).strip()
                            for r in rows
                            if isinstance(r, dict)
                        )
                    )
                if not people or not all(people) or len(people) > 256:
                    raise ValueError("No valid participants found.")
                name = (
                    _text(thread.get("title") or "").strip() or ", ".join(people)[:256]
                )
                # Prefer Instagram's stable path to a mutable conversation title.
                path = _text(thread.get("thread_path") or "", 1024).strip("/")
                external = _platform_id(thread.get("thread_id"))
                if external:
                    key = _key("thread", external)
                elif path:
                    key = _key("path", path)
                else:
                    key = _key("people", sorted(people), thread.get("title") and name)
                if key not in threads:
                    if len(threads) >= MAX_THREADS:
                        raise ValueError("Too many conversations in one upload.")
                    threads[key] = {
                        "key": key,
                        "participants": people,
                        "name": name,
                        "messages": [],
                        "folder": folder,
                    }
                target = threads[key]
                if target["folder"] != folder and not (path or external):
                    raise ValueError(
                        "Two folders have indistinguishable threads. Import them separately."
                    )
                target["participants"] = list(
                    dict.fromkeys(target["participants"] + people)
                )
                if len(target["participants"]) > 256:
                    raise ValueError("Too many participants.")
                target["name"] = name
                target["messages"].extend(_message(row, key, counts) for row in rows)
    except (
        UnicodeError,
        json.JSONDecodeError,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        RecursionError,
        EOFError,
        RuntimeError,
        OSError,
        zlib.error,
        OverflowError,
    ) as exc:
        raise ValueError("Unreadable Instagram JSON or ZIP export.") from exc
    result = []
    for thread in threads.values():
        del thread["folder"]
        messages = merge_messages([], thread["messages"])
        if not messages:
            continue
        ids = {m["id"] for m in messages}
        for m in messages:
            if "replyTo" in m and m["replyTo"] not in ids:
                del m["replyTo"]
        thread["messages"] = messages
        result.append(thread)
    if not result:
        raise ValueError("No usable Instagram messages found.")
    return result


# The model session contains only public weights. Context embeddings live on the
# individual Memory instance and never enter a shared or persistent index.
MODEL_DIR = Path(__file__).resolve().parent / ".model-e5"
MODEL_NAME = "intfloat/multilingual-e5-small"
_CHECKSUMS = {
    "model.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
_MODEL_LOCK = threading.Lock()
_MODEL = None
_SPEAKERS = ("self", "partner")
_GAP = 6 * 60 * 60 * 1000
_BURST = 90_000
_WORDS = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
_EMOJI = re.compile("[\U0001f1e6-\U0001f1ff\U0001f300-\U0001faff\u2600-\u27bf]")
_QUESTION = re.compile("[?？؟]")
_FACT = re.compile(
    r"(?i)(?:\b(?:i (?:really |usually |never |always |don't |don’t )?(?:like|love|prefer|own|play|study|enjoy|work|live|eat|hate|avoid|can't stand)|"
    r"i(?:'m|’m| am) (?:studying|learning|working|into|from)|my (?:dog|cat|favourite|favorite|hobby|major)|"
    r"j’aime|j'aime|je préfère|me gusta|prefiero|ich mag)\b|我喜欢|我喜歡|私は)"
)
_STOP = frozenset(
    "a an and are as at be been by can could did do does for from have he her here hey him his how i i'm if in is it it's its just me my no not of oh on or our so that the their them there they this to up us was we what when where which who will with would you your".split()
)


class _Encoder:
    def __init__(self, root):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for file, expected in _CHECKSUMS.items():
            with (root / file).open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                    raise ValueError("Unexpected embedding checkpoint.")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=96)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        opts.log_severity_level = 3
        self.net = ort.InferenceSession(
            str(root / "model.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, strings, kind):
        import numpy as np

        # E5 asymmetric search prefixes, masked mean pooling, cosine-ready L2 normalization.
        result = []
        for start in range(0, len(strings), 8):
            inputs = self.tokenizer.encode_batch(
                [kind + ": " + s for s in strings[start : start + 8]]
            )
            mask = np.asarray([e.attention_mask for e in inputs], dtype=np.int64)
            batch = {
                "input_ids": np.asarray([e.ids for e in inputs], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            output = self.net.run(["last_hidden_state"], batch)[0]
            mean = (output * mask[..., None].astype(np.float32)).sum(1) / mask.sum(
                1, keepdims=True
            )
            norms = np.linalg.norm(mean, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms == 0).any():
                raise ValueError("Invalid embedding.")
            result.extend((mean / norms).astype(np.float32))
        return result


def _encoder():
    global _MODEL
    with _MODEL_LOCK:
        try:
            signature = tuple(
                (p, p.stat().st_size, p.stat().st_mtime_ns)
                for p in (MODEL_DIR / k for k in _CHECKSUMS)
            )
            if _MODEL is None or _MODEL[0] != signature:
                _MODEL = signature, _Encoder(MODEL_DIR)
            return _MODEL[1]
        except Exception:
            # ONNX Runtime has provider-specific exception types. A missing
            # runtime, incompatible CPU or corrupt checkpoint is lexical-only.
            return None


def _terms(text):
    terms = set(_WORDS.findall(text.casefold()))
    terms.update(_EMOJI.findall(text))
    # Word boundaries alone miss unsegmented scripts.
    for word in re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+", text):
        terms.update(word[i : i + 2] for i in range(len(word) - 1))
    return terms - _STOP or terms


def _rate(num, den):
    return round(num / den, 4) if den else 0


def _join(rows, tail=False):
    # Keep citations aligned with the visible span, even for a long bubble run.
    pieces = []
    remaining = 1000
    for row in reversed(rows) if tail else rows:
        if remaining <= 0:
            break
        piece = row["text"][-remaining:] if tail else row["text"][:remaining]
        pieces.append((piece, row["id"]))
        remaining -= len(piece) + 1
    if tail:
        pieces.reverse()
    return "\n".join(p for p, _ in pieces), [mid for _, mid in pieces]


def _example_ids(rows):
    return list(dict.fromkeys(r["id"] for r in rows))[:4]


def _hour(row):
    return datetime.fromtimestamp(row["timestamp"] // 1000, UTC).hour


def _summary(speaker, messages, turns, starts, pairs):
    rows = [m for m in messages if m["speaker"] == speaker]
    bubbles = [t for t in turns if t[0]["speaker"] == speaker]
    openings = [m for m in starts if m["speaker"] == speaker]
    n = len(rows)
    written = [r for r in rows if not (r["attachment"] and r["text"].startswith("["))]
    words = [_WORDS.findall(r["text"].casefold()) for r in written]
    lengths = [len(w) for w in words]
    delays = [
        (reply[0]["timestamp"] - context[-1]["timestamp"]) / 60000
        for context, reply in pairs
    ]
    questions = [m for m in written if _QUESTION.search(m["text"])]
    emojis = [m for m in written if _EMOJI.search(m["text"])]
    cased = [m for m in written if m["text"].lower() != m["text"].upper()]
    lower = [m for m in cased if m["text"].islower()]
    multi = [b for b in bubbles if len(b) > 1]
    hours = Counter(_hour(m) for m in rows)
    top = Counter(
        word
        for seq in words
        for word in seq
        if word not in _STOP and 1 < len(word) <= 26 and not word.isnumeric()
    )
    popular = [word for word, count in top.most_common(6) if count >= 2]
    stats = {
        "messages": n,
        "bursts": len(bubbles),
        "sessions": len(starts),
        "replies": len(pairs),
        "medianWords": median(lengths) if lengths else 0,
        "medianReplyMinutes": round(median(delays), 2) if delays else None,
        "questionRate": _rate(len(questions), len(written)),
        "emojiRate": _rate(len(emojis), len(written)),
        "lowercaseRate": _rate(len(lower), len(cased)),
        "multiBubbleRate": _rate(len(multi), len(bubbles)),
        "initiationRate": _rate(len(openings), len(starts)),
        "topWords": popular,
        "activeHoursUTC": [h for h, _ in hours.most_common(3)],
        "reactions": sum(r["reactions"] for r in rows),
        "attachments": sum(r["attachment"] for r in rows),
    }
    observations = []

    def observe(text, examples):
        ids = _example_ids(examples)
        if ids:
            observations.append({"text": text, "ids": ids})

    if not rows:
        return {
            "summary": "No messages from this speaker in the selected history.",
            "stats": stats,
            "observations": [],
        }
    summary = (
        f"Messages: {n} across {len(bubbles)} turns. Words per text (median): {stats['medianWords']:g}. "
        f"{stats['multiBubbleRate']:.0%} of turns use multiple bubbles. "
        f"{stats['lowercaseRate']:.0%} lowercase among cased texts, "
        f"{stats['questionRate']:.0%} contain questions, {stats['emojiRate']:.0%} contain emoji."
    )
    if popular:
        summary += " Repeated words: " + ", ".join(popular) + "."
    if multi:
        observe(
            f"{len(multi)} of {len(bubbles)} turns used consecutive messages.",
            multi[-1],
        )
    asked = [(c, r) for c, r in pairs if any(_QUESTION.search(x["text"]) for x in c)]
    if asked:
        back = [(c, r) for c, r in asked if any(_QUESTION.search(x["text"]) for x in r)]
        context, response = (back or asked)[-1]
        observe(
            f"After a question, asked one back in {len(back)} of {len(asked)} replies.",
            [
                next(x for x in reversed(context) if _QUESTION.search(x["text"])),
                next((x for x in response if _QUESTION.search(x["text"])), response[0]),
            ],
        )
    if popular:
        examples = [
            m for m, seq in zip(written, words, strict=True) if popular[0] in seq
        ]
        observe(
            f"Used “{popular[0]}” {top[popular[0]]} times in this history.",
            examples[-4:],
        )
    # These are patterns of observable co-occurrence, not personality diagnoses.
    for situation, trigger, action, response in [
        (
            "an invitation",
            r"\b(?:want to|wanna|free|how about|would you like|up for|shall we|meet up)\b",
            "suggested a time or day",
            r"\b(?:[0-9]{1,2}(:[0-9]{2})? *(?:am|pm)|after|before|tomorrow|tonight|weekend|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b",
        ),
        (
            "a laugh",
            r"\b(?:lol+|lmao+|haha\w*)\b|😂|🤣",
            "also used laughter",
            r"\b(?:lol+|lmao+|haha\w*)\b|😂|🤣",
        ),
        (
            "an apology",
            r"\b(?:sorry|my bad|apologies)\b",
            "used reassuring language",
            r"\b(?:no worries|it's okay|its ok|all good|don't worry|no problem|you’re good)\b",
        ),
    ]:
        contexts = [
            (c, r)
            for c, r in pairs
            if any(re.search(trigger, x["text"], re.I) for x in c)
        ]
        hits = [
            (c, r)
            for c, r in contexts
            if any(re.search(response, x["text"], re.I) for x in r)
        ]
        if hits and len(contexts) >= 2:
            c, r = hits[-1]
            observe(
                f"After {situation}, {action} in {len(hits)} of {len(contexts)} replies.",
                [
                    next(x for x in c if re.search(trigger, x["text"], re.I)),
                    next(x for x in r if re.search(response, x["text"], re.I)),
                ],
            )
    if len(written) >= 20:
        width = min(50, len(written) // 2)
        old = median(lengths[:width])
        new = median(lengths[-width:])
        if abs(old - new) >= 2:
            observe(
                f"Median length shifted from {old:g} to {new:g} words comparing the first and last {width} messages.",
                [written[0], written[-1]],
            )
    hour = stats["activeHoursUTC"][0]
    observe(
        f"Most frequent hour was {hour:02d}:00–{hour:02d}:59 UTC ({hours[hour]} of {n} messages).",
        [m for m in rows if _hour(m) == hour][-4:],
    )
    if delays:
        typical = median(delays)
        c, r = pairs[min(range(len(delays)), key=lambda i: abs(delays[i] - typical))]
        observe(
            f"Median reply gap was {typical:.1f} min over {len(pairs)} replies within sessions.",
            [c[-1], r[0]],
        )
    # Quote explicit statements rather than inferring a trait or permanent fact.
    facts = []
    for row in reversed(written):
        text = " ".join(row["text"].split())
        match = _FACT.search(text)
        if (
            not match
            or match.start() > 20
            or _QUESTION.search(text)
            or re.search(r"(?i)@|https?://|\d{4,}|<\||password|address", text)
        ):
            continue
        snippet = text[:112] + ("…" if len(text) > 112 else "")
        if any(snippet == f[0] for f in facts):
            continue
        facts.append((snippet, row))
        if len(facts) == 2:
            break
    for snippet, row in facts:
        day = datetime.fromtimestamp(row["timestamp"] // 1000, UTC).date().isoformat()
        observe(f"Wrote on {day} UTC: “{snippet}”", [row])
    if facts:
        # Keep one explicitly attributed statement among the first five prompt cues.
        observations.insert(
            min(2, len(observations) - len(facts)), observations.pop(-len(facts))
        )
    if emojis:
        observe(
            f"Emoji appeared in {len(emojis)} of {len(written)} texts.", emojis[-4:]
        )
    if openings:
        observe(
            f"Opened {len(openings)} of {len(starts)} sessions, separated by at least 6 hours.",
            openings[-4:],
        )
    return {"summary": summary, "stats": stats, "observations": observations}


def memory_mode():
    """Does not load a model from a remote source under any circumstances."""
    return "semantic+lexical" if _encoder() else "lexical"


class Memory:
    """Snapshot the caller's allowed transcript. No access to other time slices.

    Consecutive bubbles form a single turn. A six-hour gap starts a separate
    session, matching the held-out training split. Retrieval indexes exclusively
    the incoming side of each exchange. The response is fetched after ranking.
    """

    def __init__(self, messages, *, cutoff=None, semantic=True):
        if cutoff is not None:
            _timestamp(cutoff)
        self._lock = threading.Lock()
        self._vectors = {}
        self.corrections = {}
        self._profiles = {}
        ids = set()
        rows = []
        for i, m in enumerate(messages):
            if i >= MAX_MESSAGES or not isinstance(m, dict):
                raise ValueError("Invalid memory input or too many messages.")
            t = _timestamp(m.get("timestamp"))
            if cutoff is not None and t >= cutoff:
                continue
            if m.get("speaker") not in _SPEAKERS or type(m.get("id")) not in (str, int):
                raise ValueError("Assign self and partner before building memory.")
            mid = _text(str(m["id"]))
            if not mid or mid in ids:
                raise ValueError("Missing or duplicate message ID.")
            ids.add(mid)
            reactions = m.get("reactions") or []
            # An undated reaction might have arrived after an evaluation cutoff.
            # Do not expose its text or use it as retrieval input.
            if cutoff is not None:
                reactions = [
                    r
                    for r in reactions
                    if isinstance(r, dict)
                    and type(r.get("timestamp")) is int
                    and r["timestamp"] < cutoff
                ]
            rows.append(
                {
                    "id": mid,
                    "speaker": m["speaker"],
                    "timestamp": t,
                    "text": _text(m["text"], MAX_TEXT) if "text" in m else "",
                    "attachment": bool(m.get("attachmentType")),
                    "reactions": len(reactions),
                    "replyTo": str(m.get("replyTo", "")),
                }
            )
        rows.sort(key=lambda m: m["timestamp"])
        turns = []
        starts = []
        turn_of = {}
        pairs = {s: [] for s in _SPEAKERS}
        for row in rows:
            new_session = (
                not turns or row["timestamp"] - turns[-1][-1]["timestamp"] >= _GAP
            )
            if new_session:
                starts.append(row)
                turns.append([])
                turn_of.clear()
            elif row["speaker"] != turns[-1][-1]["speaker"]:
                context = turn_of.get(row["replyTo"], turns[-1])
                if context[-1]["speaker"] == row["speaker"]:
                    context = turns[-1]
                turns.append([])
                pairs[row["speaker"]].append((context, turns[-1]))
            elif row["timestamp"] - turns[-1][-1]["timestamp"] > _BURST:
                # A delayed follow-up is a new burst but has no new incoming context.
                turns.append([])
            turns[-1].append(row)
            turn_of[row["id"]] = turns[-1]
        self._pairs = pairs
        self.burst_samples = {
            speaker: [
                _join(t)[0]
                for t in [t for t in turns if t[0]["speaker"] == speaker][-128:]
            ]
            for speaker in _SPEAKERS
        }
        self._index = {}
        self._encoder = _encoder() if semantic else None
        for speaker in _SPEAKERS:
            self._profiles[speaker] = _summary(
                speaker, rows, turns, starts, pairs[speaker]
            )

    @property
    def mode(self):
        return "semantic+lexical" if self._encoder else "lexical"

    @property
    def model(self):
        return MODEL_NAME if self._encoder else None

    def profile(self, speaker):
        if speaker not in _SPEAKERS:
            raise ValueError("Choose self or partner.")
        profile = copy.deepcopy(self._profiles[speaker])
        profile["stats"]["mode"] = self.mode
        return profile

    def _documents(self, speaker):
        if speaker not in self._index:
            docs = []
            freq = Counter()
            for context, _ in self._pairs[speaker]:
                text, ids = _join(context, tail=True)
                terms = _terms(text)
                freq.update(terms)
                docs.append((text, ids, terms))
            self._index[speaker] = docs, freq
        return self._index[speaker]

    def _dense(self, query, contexts):
        with self._lock:
            if self._encoder is None:
                return {}
            try:
                import numpy as np

                unknown = list(
                    dict.fromkeys(c for c in contexts if c not in self._vectors)
                )
                if unknown:
                    vectors = self._encoder.encode(unknown, "passage")
                    self._vectors.update(zip(unknown, vectors, strict=True))
                q = self._encoder.encode([query], "query")[0]
                matrix = np.stack([self._vectors[c] for c in contexts])
                scores = np.einsum("ij,j->i", matrix, q)
                # Bound the passage cache even if every later query introduces new hits.
                if len(self._vectors) > 512:
                    self._vectors = {c: self._vectors[c] for c in contexts}
                return dict(zip(contexts, scores.tolist(), strict=True))
            except Exception:
                self._encoder = None
                self._vectors.clear()
                return {}

    def retrieve(self, speaker, query: str, limit=3) -> list[dict]:
        if speaker not in _SPEAKERS or type(limit) is not int or not 0 <= limit <= 100:
            raise ValueError("Expected a speaker and a result limit from 0 to 100.")
        if not isinstance(query, str):
            raise ValueError("Expected query text.")
        query = query.strip()[-1000:]
        if not query or not limit:
            return []
        docs, freq = self._documents(speaker)
        n = len(docs)
        if not n:
            return []
        terms = _terms(query)
        weights = {t: math.log1p((n + 0.5) / (freq[t] + 0.5)) for t in terms}
        denom = sum(weights.values()) or 1
        lexical = []
        for text, _, bag in docs:
            overlap = terms.intersection(bag)
            value = sum(weights[w] for w in overlap) / denom
            if text.casefold() == query.casefold():
                value = 1.25
            lexical.append(value)
        # Search all contexts lexically. Bound first-query CPU cost on long
        # histories with a recent window, a historical sample and lexical hits.
        selected = set(range(max(0, n - 96), n))
        if n > 96:
            older = n - 96
            selected.update(i * older // min(32, older) for i in range(min(32, older)))
        hits = sorted(
            (i for i in range(n) if lexical[i] > 0),
            key=lambda i: (lexical[i], i),
            reverse=True,
        )
        selected.update(hits[: max(16, limit)])
        contexts = [docs[i][0] for i in sorted(selected)]
        dense = self._dense(query, contexts)
        scores = []
        for i in selected:
            text = docs[i][0]
            similarity = dense.get(text, 0)
            if not lexical[i] and similarity < 0.78:
                continue
            score = similarity + 0.095 * lexical[i] if dense else lexical[i]
            scores.append((score, i))
        result = []
        for _, i in sorted(scores, reverse=True)[:limit]:
            context, source_ids, _ = docs[i]
            response, answer_ids = _join(self._pairs[speaker][i][1])
            result.append(
                {
                    "context": context,
                    "response": response,
                    "ids": source_ids + answer_ids,
                }
            )
        return result
