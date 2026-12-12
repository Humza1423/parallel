"""Exercise the backtest HTTP lifecycle with synthetic histories and no model loads."""

import json
import secrets
import time
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import benchmark
import history
import simulation
import training
from studio import create
from vault import Vault

URL = "http://127.0.0.1:7390"
JOBS = "/api/training/jobs/"


def conversation(speaker="self", n=12):
    other = "partner" if speaker == "self" else "self"
    rows = []
    for i in range(n):
        for j, (who, text) in enumerate(
            [(other, f"incoming {i}"), (speaker, f"withheld-{i}")]
        ):
            rows.append(
                dict(
                    id=f"{i}-{j}",
                    speaker=who,
                    text=text,
                    timestamp=1_700_000_000_000 + i * 86400000 + j * 1000,
                )
            )
    return dict(
        id="test",
        name="Fiction",
        messages=rows,
        trainingConsent=False,
        fictional=False,
        consentAt=1234,
        revision=1,
        corrections={"self": "private-correction"},
    )


@contextmanager
def service(db):
    app = create(db, runtime=SimpleNamespace(clear=lambda: None))
    with TestClient(app, base_url=URL, headers={"origin": URL}) as http:
        assert http.get("/api/state").status_code == 200
        yield http


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(history, "_encoder", lambda: None)
    monkeypatch.setattr(training, "load_base", lambda: (object(), object()))
    monkeypatch.setattr(
        training, "train", lambda *args: pytest.fail("backtest must not train")
    )
    monkeypatch.setattr(
        training,
        "apply",
        lambda *args: pytest.fail("backtest must not attach an adapter"),
    )
    calls = []

    def generate(model, tokenizer, requests, check):
        check()
        calls.append(json.dumps(requests))
        yield 0, "draw " + str(len(calls)), 10, 2

    monkeypatch.setattr(simulation, "generate", generate)
    with patch("scoring.Accumulator"):
        yield calls


def submit(http, speaker="self", cid="test", **config):
    res = http.post(
        "/api/backtests", json=dict(conversationId=cid, speaker=speaker, **config)
    )
    assert res.status_code == 200, res.text
    assert set(res.json()) == {"id"}
    return JOBS + res.json()["id"]


def completed(http, path):
    for _ in range(300):
        job = http.get(path).json()
        if job["status"] not in ("queued", "running"):
            assert job["status"] == "completed", job
            return job
        time.sleep(0.01)
    pytest.fail("Backtest did not complete")


@pytest.mark.parametrize("speaker", ["self", "partner"])
def test_real_split_no_training_no_reference_disclosure(speaker, fake_model):
    db = Vault()
    db.put("conversation", conversation(speaker))
    with service(db) as http:
        detail = http.get("/api/conversations/test").json()
        info = detail["backtests"][speaker]
        assert info == dict(
            eligible=True,
            sessions=12,
            replies=12,
            train_sessions=8,
            validation_sessions=2,
            test_sessions=2,
            train_count=8,
            validation_count=2,
            holdout_count=2,
        )
        other = "partner" if speaker == "self" else "self"
        assert detail["backtests"][other] == dict(eligible=False, sessions=0, replies=0)
        path = submit(http, speaker, repeats=3, limit=8)
        job = completed(http, path)
        assert job["kind"] == "backtest" and not job["active"] and "meta" not in job
        assert job["created"] <= job["completed"]
        assert job["progress"] == dict(stage="retrieval", step=18, total=18)
        assert len(fake_model) == 18
        report = job["report"]
        assert report["candidate"] == "retrieval" and report["baseline"] == "base"
        assert not report["promote"] and report["wins"] is None
        assert report["total"] == 2 and report["judged"] == 0
        assert set(report["modes"]) == {"base", "profile", "retrieval"}
        assert all(
            m["samples"] == 6 and m["situations"] == 2 for m in report["modes"].values()
        )
        assert report["experiment"]["speaker"] == speaker
        assert not db.get("weights", job["id"])
        assert "draw " not in json.dumps(job)
        data = http.get(path + "/review").json()
        assert set(data) == {"pair", "report"}
        pair = data["pair"]
        assert set(pair) == {"a", "b", "context", "id"}
        assert pair["context"] == [{"speaker": other, "text": "incoming 10"}]
        private = db.get("review", job["id"])
        assert "key" in private["session"]
        serialized = json.dumps([job, data, private, fake_model])
        for leak in (
            "withheld-8",
            "withheld-9",
            "withheld-10",
            "withheld-11",
            "private-correction",
        ):
            assert leak not in serialized
        assert http.get("/api/conversations/test").json()["jobs"] == [job]
        assert http.post(path + "/activate").status_code == 403
        assert http.post(path + "/rollback").status_code == 403
        assert http.post(path + "/evaluate").status_code == 400
        assert (
            http.post(
                "/api/training/jobs", json=dict(conversationId="test", speaker=speaker)
            ).status_code
            == 403
        )


def test_reports_and_blind_votes_survive_encrypted_restart(tmp_path):
    path = tmp_path / "fixture.db"
    key = secrets.token_bytes(32)
    db = Vault(path, key)
    db.put("conversation", conversation(n=60))
    with service(db) as http:
        job_path = submit(http, limit=8, repeats=1)
        job = completed(http, job_path)
        pair = http.get(job_path + "/review").json()["pair"]
        vote = dict(id=pair["id"], choice="tie")
        data = http.post(job_path + "/review", json=vote).json()
        assert data["report"]["judged"] == 1 and data["report"]["ties"] == 1
        assert http.post(job_path + "/review", json=vote).status_code == 400
    db.conn.close()
    assert (
        b"withheld-" not in path.read_bytes() and b"incoming" not in path.read_bytes()
    )
    db = Vault(path, key)
    with service(db) as http:
        assert http.get(job_path + "/review").json() == data
        # A vote for retrieval in every remaining situation still cannot activate weights.
        answer = db.get("review", job["id"])["session"]["key"]
        while (pair := data["pair"]) is not None:
            data = http.post(
                job_path + "/review",
                json=dict(id=pair["id"], choice=answer[pair["id"]]),
            ).json()
        report = data["report"]
        assert report["wins"] == 7 and report["losses"] == 0 and report["lower95"] > 0.5
        assert (
            not report["promote"]
            and http.post(job_path + "/activate").status_code == 403
        )
        assert http.get(job_path).json()["report"] == report
        assert http.patch(
            "/api/conversations/test", json={"corrections": {"self": "new"}}
        ).is_success
        assert http.get(job_path).json()["report"] == report
        assert http.patch(
            "/api/conversations/test", json={"excluded": ["0-0"]}
        ).is_success
        assert http.get(job_path).status_code == 404
        assert db.get("review", job["id"]) is None
    db.conn.close()


def test_access_eligibility_and_limits():
    db = Vault()
    c = conversation(n=2)
    del c["consentAt"]
    db.put("conversation", c)
    request = dict(conversationId="test", speaker="self")
    with service(db) as http:
        assert http.post("/api/backtests", json=request).status_code == 403
        db.put("conversation", conversation(n=2))
        short = http.post("/api/backtests", json=request)
        assert short.status_code == 422 and "three sessions" in short.text
        for invalid in (
            {"limit": 0},
            {"limit": 65},
            {"limit": True},
            {"repeats": 6},
            {"repeats": 0},
            {"speaker": "other"},
            {"trainingConsent": True},
        ):
            assert (
                http.post("/api/backtests", json=request | invalid).status_code == 422
            )
        assert not db.all("job")
        db.put("conversation", conversation(n=3))
        job = completed(http, submit(http))
        assert (job["limit"], job["repeats"], job["report"]["total"]) == (8, 2, 1)
        for speaker in ("self", "partner"):
            assert (
                completed(http, submit(http, speaker, "maya", limit=1, repeats=1))[
                    "report"
                ]["total"]
                == 1
            )


def test_cancel_does_not_publish_a_review(monkeypatch):
    active = Event()

    def wait(model, tokenizer, requests, check):
        active.set()
        for _ in range(200):
            time.sleep(0.005)
            check()
        yield 0, "orphan", 1, 1

    monkeypatch.setattr(simulation, "generate", wait)
    db = Vault()
    db.put("conversation", conversation())
    with service(db) as http:
        path = submit(http)
        assert active.wait(4)
        assert http.post(path + "/cancel").is_success
        assert http.get(path).json()["status"] == "cancelled"
        assert http.get(path + "/review").status_code == 404
    assert not db.all("review")


def test_backtest_ties_duplicates_and_counts():
    c = conversation(n=20)
    for m in c["messages"][-6::2]:
        m["text"] = "repeated incoming"
    split = training.split(c["messages"], "self", minimum=1)
    cases = benchmark.situations(split, 64)
    assert len(cases) == 1
    values = [["same", "same"]]
    result = benchmark.summarize(
        split, cases, {"retrieval": values, "base": values}, 2, None
    )
    result.judge(result.next_pair()["id"], "a")
    assert result.report()["ties"] == 1 and not result.promote()


@pytest.mark.parametrize("config", [None, {"limit": 2, "repeats": 1}])
def test_adapter_evaluation_defaults_and_review_gate(config, fake_model, monkeypatch):
    db = Vault()
    c = conversation(n=100)
    c["trainingConsent"] = True
    db.put("conversation", c)
    digest = training.split(c["messages"], "self").digest
    # Older trained jobs have no kind or timing properties.
    job = dict(
        id="prior",
        conversationId="test",
        speaker="self",
        active=False,
        status="completed",
        meta={"speaker": "self", "source_sha256": digest, "sha256": "example"},
    )
    db.put("job", job)
    db.put("weights", job, blob=b"candidate")
    applied = []
    monkeypatch.setattr(
        training, "apply", lambda model, payload, meta: applied.append(payload)
    )
    with service(db) as http:
        path = JOBS + job["id"]
        evaluate = path + "/evaluate"
        assert http.post(path + "/activate").status_code == 404
        assert http.post(evaluate, json={"limit": 65}).status_code == 422
        assert http.post(evaluate, json={"repeats": 0}).status_code == 422
        assert http.post(evaluate, **({"json": config} if config else {})).is_success
        result = completed(http, path)
        assert applied == [b"candidate"]
        limit, repeats = (2, 1) if config else (8, 2)
        assert (result["limit"], result["repeats"]) == (limit, repeats)
        assert len(fake_model) == 4 * limit * repeats
        assert not result["active"] and not result["report"]["promote"]
        assert result["report"]["candidate"] == "adapter"
        assert result["report"]["baseline"] == "retrieval"
        assert http.post(evaluate).status_code == 400
        assert http.post(path + "/activate").status_code == 400
        # The server must recompute from the private review even if a stale
        # aggregate incorrectly marks the adapter as eligible.
        result["report"]["promote"] = True
        db.put("job", result)
        assert http.post(path + "/activate").status_code == 400
        review = http.get(path + "/review").json()
        choices = db.get("review", job["id"])["session"]["key"]
        while pair := review["pair"]:
            review = http.post(
                path + "/review", json={"id": pair["id"], "choice": choices[pair["id"]]}
            ).json()
        if limit < 8:
            assert not review["report"]["promote"]
            assert http.post(path + "/activate").status_code == 400
        else:
            assert review["report"]["promote"]
            assert http.post(path + "/activate").json()["active"]
            assert not http.post(path + "/rollback").json()["active"]
