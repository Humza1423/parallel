"""Smoke real four-turn profiles over loopback without requiring Chrome."""

import json
import os
import sys
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

base = os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385")
url = urlsplit(base)
if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost"):
    raise ValueError("Use the local Parallel server")
with urlopen(base + "/config", timeout=20) as req:
    profiles = json.load(req)["people"]
failures = []
for name in sys.argv[1:] or profiles:
    cfg = {**profiles[name]["config"], "turns": 4}
    rows = [[] for _ in range(3)]
    notes = 0
    final = None
    req = Request(
        base + "/run", json.dumps(cfg).encode(), {"Content-Type": "application/json"}
    )
    with urlopen(req, timeout=205) as stream:
        for line in stream:
            event = json.loads(line)
            if event["type"] == "message":
                m = event["message"]
                branch = event["branch"]
                target = rows[branch]
                assert m["id"] == len(target) + 1
                assert m["speaker"] == (name if len(target) % 2 else "Jules")
                if branch == 1 and m["speaker"] == "Jules":
                    assert len(m["text"].split()) <= 8 and "?" not in m["text"]
                target.append(m)
            if event["type"] == "evaluation":
                for mid, note in event["result"].values():
                    assert rows[event["branch"]][mid - 1]["id"] == mid and note
                    notes += 1
            if event["type"] == "finish":
                final = event
    assert final
    print(
        name, final["state"], final["ms"], notes, "notes", final["metrics"], flush=True
    )
    if final["state"] != "completed" or notes != 15:
        failures.append(name)
assert not failures, failures
