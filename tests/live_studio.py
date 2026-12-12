"""Exercise a real MLX worker over HTTP. Requires a clean, ephemeral QA instance."""

import json
import sys
from io import BytesIO
from zipfile import ZipFile

import httpx

from examples import examples

host = "http://127.0.0.1:7391"
client = httpx.Client(base_url=host, headers={"origin": host}, timeout=300)
state = client.get("/api/state").json()
if state["persistent"] or any(not c["fictional"] for c in state["conversations"]):
    sys.exit("Start a clean ephemeral instance on 7391.")


def post(endpoint, **kwargs):
    response = client.post("/api/" + endpoint, **kwargs)
    response.raise_for_status()
    return response.json()


def finish(id):
    with client.stream("GET", f"/api/runs/{id}/events") as stream:
        seq = -1
        for line in stream.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                assert event["seq"] > seq
                seq = event["seq"]
                if event["status"] not in ("queued", "running"):
                    print(
                        event["status"],
                        event.get("metrics"),
                        [(b["status"], b.get("error")) for b in event["branches"]],
                        flush=True,
                    )
                    assert all(b["status"] == "completed" for b in event["branches"])
                    return event
    raise AssertionError("Truncated stream")


source = list(examples())[2]["messages"]
buf = BytesIO()
with ZipFile(buf, "w") as archive:
    for i, rows in enumerate((source[8:], source[:8]), 1):
        export = {
            "participants": [{"name": "self"}, {"name": "partner"}],
            "thread_path": "inbox/example",
            "messages": [
                {
                    "sender_name": m["speaker"],
                    "content": m["text"],
                    "timestamp_ms": m["timestamp"],
                }
                for m in reversed(rows)
            ],
        }
        archive.writestr(f"messages/inbox/example/message_{i}.json", json.dumps(export))
preview = post("imports/preview", files={"file": ("instagram.zip", buf.getvalue())})
cid = post(
    "imports/commit",
    json=dict(
        key=preview["key"],
        threadKey=preview["threads"][0]["key"],
        self="self",
        consent=True,
    ),
)["id"]
try:
    c = client.get("/api/conversations/" + cid).json()
    assert [m["text"] for m in c["messages"]] == [m["text"] for m in source]
    print("Imported", c["count"], c["profiles"]["self"]["stats"]["mode"], flush=True)
    draft = "How about a walk by the lake?"
    run = finish(
        post(
            "runs",
            json=dict(
                conversationId=cid,
                anchorId=c["messages"][-1]["id"],
                styles=state["styles"],
                draft=draft,
                turns=4,
            ),
        )["id"]
    )
    assert 0 <= run["samplingSeed"] < 2**31
    assert run["branches"][0]["messages"][0]["text"] == draft
    fork = finish(
        post(
            f"runs/{run['id']}/fork",
            json=dict(branch=1, through=1, style="Keep this simple and friendly."),
        )["id"]
    )
    assert fork["samplingSeed"] != run["samplingSeed"]
    assert (
        fork["branches"][0] == run["branches"][0]
        and fork["branches"][2] == run["branches"][2]
    )
    assert fork["branches"][1]["messages"][0] == run["branches"][1]["messages"][0]
finally:
    client.delete("/api/conversations/" + cid).raise_for_status()
    assert client.get("/api/conversations/" + cid).status_code == 404
    print("Deleted synthetic import", flush=True)
