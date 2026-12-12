"""One generation batch per round, with independent KV slots for each history."""

import os
import time
from pathlib import Path


class LocalModel:
    def __init__(self):
        os.environ["HF_HUB_OFFLINE"] = "1"
        from mlx_lm import load

        path = Path(__file__).parent / ".model"
        if not (path / "model.safetensors").exists():
            raise FileNotFoundError("Run ./setup.sh first")
        self.model, self.tok = load(str(path))

    def stream(self, requests, judge, check):
        from mlx_lm.generate import BatchGenerator
        from mlx_lm.sample_utils import make_sampler

        # A literal assistant prefix only establishes the output format. The
        # model supplies the entire text, including the decision to end a chat.
        prefixes = [
            '{"Clarity":"'
            if judge
            else ("" if "format SAY:" in pair[0]["content"] else '{"text":"')
            for pair in requests
        ]
        prompts = [
            self.tok.apply_chat_template(
                pair, add_generation_prompt=True, tokenize=True
            )
            + self.tok.encode(prefix, add_special_tokens=False)
            for pair, prefix in zip(requests, prefixes, strict=True)
        ]
        if any(len(prompt) > 4096 for prompt in prompts):
            raise ValueError("Conversation too long")
        gen = BatchGenerator(
            self.model,
            stop_tokens=[[t] for t in self.tok.eos_token_ids],
            sampler=make_sampler(temp=0.12 if judge else 0.55, top_p=0.9),
            max_tokens=320 if judge else 88,
            completion_batch_size=3,
            prefill_batch_size=3,
        )
        deadline = time.monotonic() + 45
        try:
            ids = gen.insert(prompts)
            output = {uid: [] for uid in ids}
            while True:
                check()
                if time.monotonic() > deadline:
                    raise TimeoutError
                results = gen.next_generated()
                if not results:
                    break
                for result in results:
                    tokens = output[result.uid]
                    if result.finish_reason != "stop":
                        tokens.append(result.token)
                    if result.finish_reason:
                        i = ids.index(result.uid)
                        yield (
                            i,
                            prefixes[i] + self.tok.decode(tokens),
                            len(prompts[i]),
                            len(tokens),
                        )
        finally:
            gen.close()
