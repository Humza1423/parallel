"""Constrain the structure of each row while its text is still being generated."""

from collections import deque

from engine import DIMENSIONS


def delimiters(vocabulary):
    # Qwen's BPE can fold the last punctuation, quote, brace and newline
    # into a single token. Preserve punctuation before the *closing* quote.
    return {
        tid: piece.partition('"')[0]
        for piece, tid in vocabulary.items()
        if '"' in piece and all(c in ".,!?:; " for c in piece.partition('"')[0])
    }


class Frame:
    """State belongs to one row only. No completion is edited after decoding."""

    def __init__(self, judge, encode, closing):
        self.fields = deque(DIMENSIONS[1:] if judge else ())
        self.judge = judge
        self.encode = encode
        self.closing = closing
        self.pending = deque()
        self.mode = "text"

    def emit(self, token):
        if self.mode == "decision":
            self.mode = "done"
            self.pending.extend(self.encode("}"))
        elif token in self.closing:
            tail = self.closing[token]
            if self.fields:
                tail += '","' + self.fields.popleft() + '":"'
            elif self.judge:
                tail += '"}'
                self.mode = "done"
            else:
                tail += '","end":'
                self.mode = "decision"
            self.pending.extend(self.encode(tail))
            return self.pending.popleft()
        return token


class StructuredSampler:
    def __init__(self, frame, sample, eos, excluded):
        self.frame = frame
        self.sample = sample
        self.eos = eos
        self.excluded = excluded
        self.bools = [frame.encode(s)[0] for s in ("false", "true")]

    def __call__(self, logprobs):
        import mlx.core as mx

        row = self.frame
        if row.pending:
            token = row.pending.popleft()
        elif row.mode == "done":
            token = self.eos
        elif row.mode == "decision":
            # Both legal values fit in one token in the pinned tokenizer.
            index = mx.argmax(logprobs[:, self.bools], axis=-1).item()
            token = row.emit(self.bools[index])
        else:
            # Avoid fabricating phone numbers and exact meeting times.
            scores = logprobs.at[:, self.excluded].add(-float("inf"))
            token = row.emit(self.sample(scores).item())
        return mx.array([token], dtype=mx.uint32)
