"""API integration tests. All messages are synthetic. Never called by the server."""

import json
import secrets
import time
from threading import Event

import pytest
from fastapi.testclient import TestClient

import simulation
from studio import create
from vault import Vault

URL = "http://127.0.0.1:7390"


def sample():
    return {
        "participants": [{"name": "Example"}, {"name": "Other"}],
        "thread_path": "inbox/fixture",
        "messages": [
            {
                "sender_name": "Other" if n % 2 else "Example",
                "content": f"fictional text {n}",
                "timestamp_ms": 1000 * n,
            }
            for n in range(1, 10)
        ],
    }


def preview(client):
    result = client.post(
        "/api/imports/preview", files={"file": ("message_1.json", json.dumps(sample()))}
    )
    assert result.status_code == 200, result.text
    data = result.json()
    return dict(
        key=data["key"],
        threadKey=data["threads"][0]["key"],
        self="Example",
        consent=True,
    )


def commit(client):
    response = client.post("/api/imports/commit", json=preview(client))
    assert response.status_code == 200, response.text
    return response.json()["id"]


class Runtime(simulation.Runtime):
    def weights(self, adapter=None):
        return None, None

    def clear(self):
        pass


@pytest.fixture
def http(monkeypatch):
    count = 0

    def generate(model, tok, requests, check):
        nonlocal count
        for i, _req in enumerate(requests):
            count += 1
            check()
            yield i, f"generated {count}", 1, 1

    monkeypatch.setattr(simulation, "generate", generate)
    with TestClient(
        create(Vault(), runtime=Runtime()), base_url=URL, headers={"origin": URL}
    ) as client:
        client.config = client.get("/api/state").json()
        yield client


def test_secure(http):
    assert (
        http.get("/api/state", headers={"host": "untrusted.example"}).status_code == 403
    )
    assert (
        http.get(
            "/api/state", headers={"origin": "https://untrusted.example"}
        ).status_code
        == 403
    )
    http.cookies.clear()
    assert http.get("/api/conversations/maya").status_code == 401


def test_import(http):
    p = preview(http)
    assert (
        http.post("/api/imports/commit", json={**p, "consent": False}).status_code
        == 400
    )
    cid = commit(http)
    assert commit(http) == cid
    path = "/api/conversations/" + cid
    c = http.get(path).json()
    assert c["count"] == 9 and c["messages"][0]["speaker"] == "partner"
    assert (
        http.post(
            "/api/training/jobs", json=dict(conversationId=cid, speaker="partner")
        ).status_code
        == 403
    )
    excluded = c["messages"][0]["id"]
    assert (
        http.patch(
            path, json={"excluded": [excluded], "trainingConsent": True}
        ).status_code
        == 200
    )
    r = http.post(
        "/api/training/jobs", json=dict(conversationId=cid, speaker="partner")
    )
    assert r.status_code == 422 and "100" in r.text
    commit(http)
    assert http.get(path).json()["count"] == 8
    assert http.delete(path).status_code == 200
    assert http.get(path).status_code == 404


def get_end(http, id):
    for _ in range(200):
        r = http.get("/api/runs/" + id).json()
        if r["status"] not in ("queued", "running"):
            assert r["status"] == "completed", r
            return r
        time.sleep(0.05)
    pytest.fail("Stalled run")


def test_fork_draft_and_citations(http):
    cid = commit(http)
    c = http.get("/api/conversations/" + cid).json()
    draft = "  this is my draft\nexactly! "
    args = dict(
        conversationId=cid,
        anchorId=c["messages"][4]["id"],
        draft=draft,
        styles=simulation.STYLES,
        turns=4,
    )
    result = http.post("/api/runs", json=args)
    rid = result.json()["id"]
    run = get_end(http, rid)
    assert run["metrics"]["calls"] == 11
    assert run["branches"][0]["messages"][0]["text"] == draft
    assert all(len(b["messages"]) == 4 for b in run["branches"])
    for note in run["comparison"]:
        assert set(note["ids"]) <= {
            m["id"] for m in run["branches"][note["branch"]]["messages"]
        }
    assert (
        "event-stream"
        in http.get("/api/runs/" + rid + "/events").headers["content-type"]
    )
    fork = http.post(
        "/api/runs/" + rid + "/fork", json=dict(branch=0, through=2, style="informal")
    )
    child = get_end(http, fork.json()["id"])
    assert child["branches"][1:] == run["branches"][1:]
    assert child["branches"][0]["messages"][:2] == run["branches"][0]["messages"][:2]
    assert child["branches"][0]["messages"][2:] != run["branches"][0]["messages"][2:]
    db = http.app.state.db
    db.put("weights", dict(id="x", conversationId=cid), blob=b"private")
    http.delete("/api/conversations/" + cid)
    assert not db.get("weights", "x")
    assert http.get("/api/runs/" + rid).status_code == 404


def test_cutoff_and_separation(http, monkeypatch):
    cid = commit(http)
    path = "/api/conversations/" + cid
    http.patch(path, json={"corrections": {"partner": "unseenCorrection"}})
    c = http.get(path).json()
    seen = []

    def capture(model, tok, requests, check):
        for i, request in enumerate(requests):
            seen.append(json.dumps(request))
            yield i, "unique" + str(len(seen)), 1, 1

    monkeypatch.setattr(simulation, "generate", capture)
    args = dict(
        conversationId=cid,
        anchorId=c["messages"][2]["id"],
        topic="privateGoal",
        styles=["AAA", "BBB", "CCC"],
        turns=2,
    )
    get_end(http, http.post("/api/runs", json=args).json()["id"])
    assert len(seen) == 6
    assert all(
        "fictional text 4" not in r and "unseenCorrection" not in r for r in seen
    )
    assert all("privateGoal" in r for r in seen[:3])
    for i, r in enumerate(seen[3:]):
        assert "privateGoal" not in r and not any(s in r for s in args["styles"])
        assert ["unique" + str(j) in r for j in (1, 2, 3)] == [j == i for j in range(3)]


def test_cancel(http, monkeypatch):
    started = Event()

    def wait(model, tok, requests, check):
        started.set()
        for _ in range(100):
            time.sleep(0.01)
            check()
        yield 0, "orphan", 1, 1

    monkeypatch.setattr(simulation, "generate", wait)
    cid = commit(http)
    c = http.get("/api/conversations/" + cid).json()
    args = dict(
        conversationId=cid, anchorId=c["messages"][-1]["id"], styles=simulation.STYLES
    )
    rid = http.post("/api/runs", json=args).json()["id"]
    assert started.wait(5)
    path = "/api/runs/" + rid
    http.post(path + "/cancel")
    assert http.get(path).json()["status"] == "cancelled"
    http.delete("/api/conversations/" + cid)
    assert http.get(path).status_code == 404


def test_encrypted_restart(tmp_path):
    path = tmp_path / "test.db"
    key = secrets.token_bytes(32)
    db = Vault(path, key)
    db.put("run", dict(id="probe", status="running", draft="secret-sentinel"))
    db.conn.close()
    assert b"secret-sentinel" not in path.read_bytes()
    db = Vault(path, key)
    assert db.get("run", "probe")["status"] == "failed"
    assert db.get("run", "probe")["draft"] == "secret-sentinel"
    db.conn.close()


def test_close_marker_and_context():
    assert simulation.split_ending("see you then\n<end>", 4) == ("see you then", True)
    assert simulation.split_ending("<end>", 1) == ("<end>", False)
    assert simulation.validate_response("<end>", [], [], 2) == []
    with pytest.raises(ValueError):
        simulation.validate_response("ok\npartner: padded line", [], [], 2)


def test_remote_owner(monkeypatch):
    host = "studio.tailnet.example"
    monkeypatch.setenv("PARALLEL_HOST", host)
    monkeypatch.setenv("PARALLEL_OWNER", "owner@example.com")
    origin = "https://" + host
    with TestClient(create(Vault(), runtime=Runtime()), base_url=origin) as client:
        assert client.get("/api/state").status_code == 403
        client.headers.update({"Tailscale-User-Login": "someone@example.com"})
        assert client.get("/api/state").status_code == 403
        client.headers.update(
            {"Tailscale-User-Login": "owner@example.com", "Origin": origin}
        )
        r = client.get("/api/state")
        assert r.status_code == 200 and "Secure" in r.headers["set-cookie"]
        assert client.get("/api/conversations/maya").status_code == 200
        client.headers.update({"Tailscale-User-Login": "someone@example.com"})
        assert client.get("/api/conversations/maya").status_code == 403


def test_training_revocation(http, monkeypatch):
    import training

    cid = commit(http)
    path = "/api/conversations/" + cid
    http.patch(path, json={"trainingConsent": True})
    monkeypatch.setattr(training, "split", lambda *args: None)

    def adapter(messages, speaker, progress, check):
        progress({"stage": "training", "step": 1, "total": 1})
        check()
        return b"private-adapter", {"speaker": speaker}

    monkeypatch.setattr(training, "train", adapter)
    jobs = "/api/training/jobs"
    jid = http.post(jobs, json=dict(conversationId=cid, speaker="self")).json()["id"]
    job = jobs + "/" + jid
    for _ in range(100):
        if http.get(job).json()["status"] == "completed":
            break
        time.sleep(0.01)
    assert http.app.state.db.get("weights", jid) == b"private-adapter"
    assert http.post(job + "/activate").status_code == 404
    assert http.patch(path, json={"trainingConsent": False}).status_code == 200
    assert not http.app.state.db.get("weights", jid)
    assert http.get(job).status_code == 404


def test_learned_rhythm_and_burst_boundaries():
    from history import Memory

    rows = [
        dict(id=str(i), text="hi", timestamp=t, speaker="self")
        for i, t in enumerate([0, 90_000, 180_001])
    ]
    profile = Memory(rows, semantic=False).profile("self")
    assert profile["stats"]["bursts"] == 2
    estimates = simulation.rhythm(profile, [{"response": "what time?"}])
    assert estimates["question"] == 0.25


def test_cadence_only_promotes_plausible_stops():
    from types import SimpleNamespace

    import mlx.core as mx

    tokens = SimpleNamespace(encode=lambda s, **kw: s.split(), eos_token_id=2)
    dialog = simulation.Dialogue()
    assert not simulation.cadence(tokens, dialog)
    dialog.burst_samples = ["i see", "all good", "oh ok", "okay"]
    (bias,) = simulation.cadence(tokens, dialog)
    for _ in range(4):
        assert bias(None, mx.array([[0.0, 1.0, -2.0]])).tolist() == [[0.0, 1.0, -2.0]]
    assert bias(None, mx.array([[0.0, 1.0, -2.0]])).tolist()[0][2] > -2
    assert bias(None, mx.array([[0.0, 1.0, -15.0]])).tolist() == [[0.0, 1.0, -15.0]]
