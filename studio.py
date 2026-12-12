"""Single-owner web service. Run as a single process with one serialized GPU executor."""

import asyncio
import copy
import json
import os
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints
from starlette.formparsers import MultiPartParser

import history
import simulation as sim
from vault import Vault, unlock

os.environ["HF_HUB_OFFLINE"] = "1"
# Keep uploads off plaintext temporary storage. HTTP ingress enforces the same cap.
MultiPartParser.spool_max_size = history.MAX_ARCHIVE + 16384
ROOT = Path(__file__).resolve().parent
SPEAKERS = ("self", "partner")
ACTIVE = ("queued", "running")
Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
StyleList = Annotated[list[Short], Field(min_length=3, max_length=3)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Styles(Input):
    styles: StyleList


class Start(Styles):
    conversationId: str
    anchorId: str
    draft: str = Field(default="", max_length=1500)
    topic: str = Field(default="", max_length=1500)
    turns: int = Field(default=12, ge=2, le=40)


class Fork(Input):
    branch: int = Field(ge=0, le=2)
    through: int = Field(ge=0, le=40)
    style: Short


class Commit(Input):
    key: str
    threadKey: str
    self: str
    consent: StrictBool
    trainingConsent: StrictBool = False
    excluded: list[str] = []


class Edit(Input):
    excluded: list[str] = []
    trainingConsent: StrictBool | None = None
    corrections: (
        dict[Literal["self", "partner"], Annotated[str, Field(max_length=500)]] | None
    ) = None


class Train(Input):
    conversationId: str
    speaker: Literal["self", "partner"]


class Evaluation(Input):
    limit: int = Field(default=8, ge=1, le=64)
    repeats: int = Field(default=2, ge=1, le=5)


class Backtest(Train, Evaluation):
    pass


class Vote(Input):
    id: str
    choice: Literal["a", "b", "tie"]


def now():
    return int(time.time() * 1000)


def uid():
    return secrets.token_hex(16)


def require(ok, message, code=400):
    if not ok:
        raise HTTPException(code, message)


def summary(c):
    last = c["messages"][-1]
    return dict(
        id=c["id"],
        name=c["name"],
        fictional=c["fictional"],
        portrait=c.get("portrait"),
        last=last["text"][:140],
        timestamp=last["timestamp"],
        count=len(c["messages"]),
    )


def prefix(c, anchor):
    for i, m in enumerate(c["messages"]):
        if m["id"] == anchor:
            return c["messages"][: i + 1]
    raise HTTPException(400, "Starting message unavailable.")


def valid_selection(ms):
    require(
        {m["speaker"] for m in ms} == set(SPEAKERS), "Keep messages from both people."
    )


def create(vault=None, port=7390, runtime=None):
    db = vault if vault is not None else unlock()
    executor = ThreadPoolExecutor(1, thread_name_prefix="inference")
    runtime = runtime or sim.Runtime()
    pending = {}
    previews = {}
    lock = db.lock
    session = secrets.token_urlsafe(32)
    cookie = f"parallel_session_{port}"
    idle_timer = None

    def schedule_unload():
        nonlocal idle_timer
        if idle_timer:
            idle_timer.cancel()

        def unload():
            with lock:
                if not pending:
                    executor.submit(runtime.clear)

        idle_timer = threading.Timer(120, unload)
        idle_timer.daemon = True
        idle_timer.start()

    remote = os.getenv("PARALLEL_HOST")
    owner = os.getenv("PARALLEL_OWNER")

    @asynccontextmanager
    async def lifespan(app):
        yield
        for _, event in list(pending.values()):
            event.set()
        executor.shutdown(wait=True)
        if idle_timer:
            idle_timer.cancel()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.db = db

    @app.middleware("http")
    async def guard(req: Request, call_next):
        host = req.headers.get("host", "")
        local = host in {f"127.0.0.1:{port}", f"localhost:{port}"}
        tail = bool(
            remote
            and owner
            and host == remote
            and req.headers.get("tailscale-user-login") == owner
        )
        origin = ("http://" if local else "https://") + host
        if (
            not (local or tail)
            or req.headers.get("origin", origin) != origin
            or req.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Private access only."}, 403)
        if req.method in ("POST", "PUT", "PATCH", "DELETE"):
            if req.headers.get("origin") != origin:
                return JSONResponse({"detail": "Same-origin requests only."}, 403)
            limit = (
                history.MAX_ARCHIVE + 16384
                if req.url.path == "/api/imports/preview"
                else 4 * 1024**2
            )
            n = req.headers.get("content-length", "0")
            if not n.isdigit() or int(n) > limit or "transfer-encoding" in req.headers:
                return JSONResponse({"detail": "Request too large."}, 413)
        bootstrap = req.url.path in ("/", "/api/state") and req.method == "GET"
        if (
            not bootstrap
            and req.url.path.startswith("/api/")
            and req.cookies.get(cookie) != session
        ):
            return JSONResponse({"detail": "Reload Parallel to sign in."}, 401)
        res = await call_next(req)
        if bootstrap:
            res.set_cookie(
                cookie,
                session,
                httponly=True,
                samesite="strict",
                secure=tail,
            )
        res.headers.update(
            {
                "cache-control": "no-store",
                "referrer-policy": "no-referrer",
                "x-content-type-options": "nosniff",
                "content-security-policy": "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'",
            }
        )
        return res

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse(
            {"detail": "Check the selected fields and message lengths."}, 422
        )

    def read(kind, id):
        obj = db.get(kind, id)
        require(obj is not None, "Item unavailable.", 404)
        return obj

    def invalidate(cid):
        for token, (owner_id, _event) in list(pending.items()):
            if owner_id == cid:
                kind = "run" if db.get("run", token) else "job"
                cancel(kind, read(kind, token))
        executor.submit(runtime.clear)

    def save(c, **kwargs):
        invalidate(c["id"])
        db.replace(c, **kwargs)

    @app.get("/api/state")
    def state():
        return dict(
            conversations=sorted(
                [summary(c) for c in db.all("conversation")],
                key=lambda c: (c["fictional"], -c["timestamp"]),
            ),
            styles=(db.get("styles", "default") or {}).get("styles", sim.STYLES),
            model="Qwen3 4B · MLX",
            memory="E5 + lexical"
            if history.memory_mode() == "semantic+lexical"
            else "Lexical",
            runs=sorted(
                [
                    {k: r[k] for k in ("id", "conversationId", "status", "created")}
                    for r in db.all("run")
                ],
                key=lambda r: -r["created"],
            ),
            persistent=db.persistent,
        )

    @app.put("/api/styles")
    def styles(data: Styles):
        db.put("styles", dict(id="default", styles=data.styles))
        return data

    @app.get("/api/conversations/{cid}")
    def conversation(cid: str):
        import training

        c = read("conversation", cid)
        mem = history.Memory(c["messages"])
        return dict(
            **summary(c),
            messages=c["messages"],
            profiles={s: mem.profile(s) for s in SPEAKERS},
            jobs=db.all("job", cid),
            backtests=training.backtest_info(c["messages"]),
            trainingConsent=c["trainingConsent"],
            corrections=c["corrections"],
        )

    @app.delete("/api/conversations/{cid}")
    def remove(cid: str):
        with lock:
            c = read("conversation", cid)
            require(not c["fictional"], "Built-in conversation.")
            save(c, delete=True)
            return {"deleted": True}

    @app.patch("/api/conversations/{cid}")
    def edit(cid: str, data: Edit):
        with lock:
            c = read("conversation", cid)
            if data.corrections is not None:
                c["corrections"] = data.corrections
            if data.trainingConsent is not None:
                c["trainingConsent"] = data.trainingConsent
                c["trainingConsentAt"] = now() if data.trainingConsent else None
            wipe = bool(data.excluded)
            if wipe:
                require(not c["fictional"], "Built-in conversation.")
                excludes = set(data.excluded)
                c["messages"] = [m for m in c["messages"] if m["id"] not in excludes]
                valid_selection(c["messages"])
                c["blocked"] = sorted(set(c.get("blocked", [])) | excludes)
                c["corrections"] = {}
            c["revision"] += 1
            save(c, wipe=wipe, revoke=data.trainingConsent is False)
            return {"id": cid}

    @app.post("/api/imports/preview")
    def preview(file: UploadFile):
        try:
            threads = history.parse_archive(file.file.read(history.MAX_ARCHIVE + 1))
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        threads = [
            t
            for t in threads
            if len(t["participants"]) == 2
            and all(m["sender"] in t["participants"] for m in t["messages"])
        ]
        require(threads, "Choose a two-person Instagram conversation.")
        k = uid()
        with lock:
            previews.clear()
            previews[k] = {t["key"]: t for t in threads}

            def expire():
                with lock:
                    previews.pop(k, None)

            timer = threading.Timer(600, expire)
            timer.daemon = True
            timer.start()
        return dict(
            key=k,
            threads=[
                dict(
                    key=t["key"],
                    name=t["name"],
                    participants=t["participants"],
                    count=len(t["messages"]),
                    first=t["messages"][0]["timestamp"],
                    last=t["messages"][-1]["timestamp"],
                )
                for t in threads
            ],
        )

    @app.get("/api/imports/{key}/{thread_key}")
    def selected(key: str, thread_key: str):
        t = previews.get(key, {}).get(thread_key)
        require(t, "Preview expired. Select the archive again.", 404)
        return t

    @app.delete("/api/imports/{key}")
    def discard(key: str):
        with lock:
            previews.pop(key, None)
        return {"deleted": True}

    @app.post("/api/imports/commit")
    def commit(data: Commit):
        require(data.consent, "Permission from both participants is required.")
        with lock:
            t = selected(data.key, data.threadKey)
            require(data.self in t["participants"], "Select your name.")
            cid = t["key"]
            prev = db.get("conversation", cid)
            prev_consent = prev.get("trainingConsent") if prev else None
            name = next(n for n in t["participants"] if n != data.self)
            c = prev or dict(
                id=cid,
                fictional=False,
                name=name,
                me=data.self,
                messages=[],
                revision=0,
                corrections={},
            )
            require(
                c["me"] == data.self and c["name"] == name,
                "Speakers changed. Check the selected identities.",
            )
            excluded = set(data.excluded) | set(c.get("blocked", []))
            new = []
            for row in t["messages"]:
                if row["id"] not in excluded:
                    m = row.copy()
                    m["speaker"] = "self" if m.pop("sender") == data.self else "partner"
                    new.append(m)
            try:
                merged = [
                    m
                    for m in history.merge_messages(c["messages"], new)
                    if m["id"] not in excluded
                ]
            except ValueError:
                raise HTTPException(
                    422, "Combined history exceeds the message limit."
                ) from None
            valid_selection(merged)
            changed = bool(prev and merged != c["messages"])
            wipe = changed and any(m["id"] in excluded for m in c["messages"])
            if changed:
                c["corrections"] = {}
            c.update(
                messages=merged,
                consentAt=now(),
                blocked=sorted(excluded),
                trainingConsent=data.trainingConsent,
                trainingConsentAt=now() if data.trainingConsent else None,
                revision=c["revision"] + int(changed or not prev),
            )
            if not prev or changed or prev_consent != data.trainingConsent:
                save(c, wipe=wipe, revoke=changed or not data.trainingConsent)
            previews.clear()
            return {"id": cid}

    def schedule(kind, item, work):
        token = item["id"]
        cid = item["conversationId"]
        stop = threading.Event()
        require(
            len(pending) < 6, "GPU queue full. Finish or cancel an earlier job.", 429
        )
        pending[token] = (cid, stop)
        db.put(kind, item)

        def check():
            if stop.is_set():
                raise sim.Cancelled

        def publish():
            with lock:
                check()
                item["seq"] = item.get("seq", 0) + 1
                db.put(kind, item)

        def execute():
            try:
                check()
                work(publish, check)
            except sim.Cancelled:
                pass
            except Exception as exc:
                with lock:
                    if not stop.is_set():
                        message = "Generation failed. Check the model files and available memory."
                        if isinstance(exc, TimeoutError):
                            message = "Model timed out. Try a shorter conversation."
                        if isinstance(exc, ValueError) and kind == "job":
                            message = "Insufficient usable conversations, or the model checkpoint failed validation."
                        print("Parallel worker:", kind, type(exc).__name__, flush=True)
                        item.update(status="failed", error=message)
                        for b in item.get("branches", []):
                            if b["status"] in ACTIVE:
                                b["status"] = "failed"
                        publish()
            finally:
                with lock:
                    if pending.get(token) == (cid, stop):
                        pending.pop(token)
                    schedule_unload()

        executor.submit(execute)
        return {"id": token}

    def cancel(kind, item):
        pair = pending.pop(item["id"], None)
        if pair:
            pair[1].set()
        if item["status"] in ACTIVE:
            item["status"] = "cancelled"
            for b in item.get("branches", []):
                if b["status"] in ACTIVE:
                    b["status"] = "cancelled"
            if kind == "run":
                item["comparison"] = sim.traceable_comparison(item["branches"])
            item["seq"] = item.get("seq", 0) + 1
            db.put(kind, item)
        return {"id": item["id"]}

    def launch(data, parent=None, fork=None):
        with lock:
            c = read("conversation", data.conversationId)
            source = prefix(c, data.anchorId)
            latest = len(source) == len(c["messages"])
            jobs = [
                j
                for j in db.all("job", c["id"])
                if j.get("kind", "training") == "training"
                and j.get("active")
                and j["status"] == "completed"
                and j.get("report", {}).get("promote") is True
                and latest
                and c["trainingConsent"]
                and review_job(j["id"])["report"]["promote"]
            ]
            versions = {j["speaker"]: j["id"] for j in jobs}
            run = dict(
                **data.model_dump(),
                id=uid(),
                created=now(),
                seq=0,
                revision=c["revision"],
                adapters=versions,
                status="queued",
                comparison=[],
                branches=[dict(status="queued", messages=[]) for _ in range(3)],
            )
            if parent:
                require(
                    parent["revision"] == c["revision"]
                    and versions == parent["adapters"],
                    "The profile has changed. Start a fresh simulation.",
                )
                require(parent["status"] not in ACTIVE, "Wait for this run to finish.")
                run["branches"] = copy.deepcopy(parent["branches"])
                b = run["branches"][fork.branch]
                last = max((m["turn"] for m in b["messages"]), default=0)
                require(fork.through <= last, "Invalid fork point.")
                require(fork.through < 40, "Fork before turn 40.")
                run["turns"] = min(40, max(run["turns"], fork.through + 4))
                b.update(
                    status="queued",
                    messages=[m for m in b["messages"] if m["turn"] <= fork.through],
                )
                b.pop("error", None)
                b.pop("stopReason", None)
                b["evidence"] = {
                    k: v
                    for k, v in b.get("evidence", {}).items()
                    if int(k) <= fork.through
                }
                run["fork"] = dict(
                    parent=parent["id"], branch=fork.branch, through=fork.through
                )
                run["styles"][fork.branch] = fork.style
                if fork.branch == 0 and not fork.through:
                    run["draft"] = ""

            def work(publish, check):
                mem = history.Memory(source)
                if latest:
                    mem.corrections = c["corrections"]
                adapters = {
                    j["speaker"]: (read("weights", j["id"]), j["meta"]) for j in jobs
                }
                check()
                runtime.simulate(run, mem, source, adapters, publish, check)

            return schedule("run", run, work)

    @app.post("/api/runs")
    def start(data: Start):
        return launch(data)

    @app.get("/api/runs/{id}")
    def get_run(id: str):
        return read("run", id)

    @app.post("/api/runs/{id}/cancel")
    def cancel_run(id: str):
        with lock:
            return cancel("run", get_run(id))

    @app.post("/api/runs/{id}/fork")
    def fork_run(id: str, data: Fork):
        r = get_run(id)
        return launch(Start(**{k: r[k] for k in Start.model_fields}), r, data)

    @app.get("/api/runs/{id}/comparison")
    def comparison(id: str):
        return get_run(id)["comparison"]

    @app.get("/api/runs/{id}/events")
    async def events(id: str):
        get_run(id)

        async def stream():
            seq = -1
            while True:
                r = db.get("run", id)
                if not r:
                    break
                if r["seq"] != seq:
                    seq = r["seq"]
                    yield f"id: {seq}\ndata: {json.dumps(r)}\n\n"
                if r["status"] not in ACTIVE:
                    break
                await asyncio.sleep(0.15)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    def authorize_job(job):
        c = read("conversation", job["conversationId"])
        if job.get("kind") == "backtest":
            require(
                c.get("fictional") is True or bool(c.get("consentAt")),
                "Permission from both participants is required.",
                403,
            )
        else:
            require(
                c["trainingConsent"],
                "Separate permission for training is required.",
                403,
            )
        return c

    def queue_job(job, evaluate=False):
        import training

        c = authorize_job(job)
        speaker = job["speaker"]
        backtest = job.get("kind") == "backtest"
        if backtest:
            available = training.backtest_info(c["messages"])[speaker]
            require(
                available["eligible"],
                "This voice needs replies in at least three sessions separated by six hours.",
                422,
            )
        else:
            try:
                training.split(c["messages"], speaker)
            except ValueError as e:
                raise HTTPException(422, str(e)) from None
        job.update(status="queued", progress={}, active=False, revision=c["revision"])
        job.setdefault("created", now())
        job.pop("error", None)
        job.pop("completed", None)

        def work(publish, check):
            runtime.clear()

            def progress(info):
                job.update(status="running", progress=info)
                publish()

            if backtest or evaluate:
                import benchmark

                # A backtest deliberately bypasses every installed adapter, even
                # one already active for this conversation and speaker.
                adapter = (
                    None if backtest else (read("weights", job["id"]), job["meta"])
                )
                review = benchmark.evaluate(
                    c["messages"],
                    speaker,
                    adapter,
                    limit=job["limit"],
                    repeats=job["repeats"],
                    progress=progress,
                    check=check,
                )
                with lock:
                    check()
                    db.put(
                        "review",
                        dict(
                            id=job["id"],
                            conversationId=c["id"],
                            session=review.to_dict(),
                        ),
                    )
                    job.update(
                        status="completed", completed=now(), report=review.report()
                    )
                    publish()
            else:
                blob, meta = training.train(c["messages"], speaker, progress, check)
                with lock:
                    check()
                    db.put("weights", job, blob=blob)
                    job.update(status="completed", completed=now(), meta=meta)
                    publish()

        return schedule("job", job, work)

    @app.post("/api/backtests")
    def backtest(data: Backtest):
        with lock:
            return queue_job(dict(id=uid(), kind="backtest", **data.model_dump()))

    @app.post("/api/training/jobs")
    def train(data: Train):
        with lock:
            return queue_job(dict(id=uid(), kind="training", **data.model_dump()))

    @app.get("/api/training/jobs/{id}")
    def get_job(id: str):
        return read("job", id)

    @app.post("/api/training/jobs/{id}/cancel")
    def cancel_job(id: str):
        with lock:
            return cancel("job", get_job(id))

    @app.post("/api/training/jobs/{id}/evaluate")
    def evaluate(id: str, data: Evaluation | None = None):
        with lock:
            job = get_job(id)
            require(
                job.get("kind", "training") == "training"
                and not job.get("active")
                and job["status"] not in ACTIVE
                and job.get("meta")
                and not job.get("report"),
                "Training required or evaluation already exists.",
            )
            job.update((data or Evaluation()).model_dump())
            queue_job(job, True)
            return job

    def review_job(id, vote=None):
        import benchmark

        with lock:
            job = get_job(id)
            authorize_job(job)
            data = read("review", id)
            require(
                job["status"] == "completed"
                and job.get("report")
                and data["conversationId"] == job["conversationId"],
                "Review unavailable.",
                404,
            )
            session = benchmark.restore(data["session"])
            expected = None
            if job.get("kind") != "backtest":
                expected = job.get("meta", {}).get("sha256")
                require(expected, "Adapter unavailable.", 409)
            require(session.adapter_sha256 == expected, "Review is out of date.", 409)
            if vote:
                pair = session.next_pair()
                require(pair and pair["id"] == vote.id, "Review is out of date.")
                session.judge(vote.id, vote.choice)
                data["session"] = session.to_dict()
                db.put("review", data)
                job["report"] = session.report()
                db.put("job", job)
            return dict(pair=session.next_pair(), report=session.report())

    @app.get("/api/training/jobs/{id}/review")
    def review(id: str):
        return review_job(id)

    @app.post("/api/training/jobs/{id}/review")
    def judge(id: str, data: Vote):
        return review_job(id, data)

    @app.post("/api/training/jobs/{id}/activate")
    def activate(id: str):
        with lock:
            j = get_job(id)
            require(
                j.get("kind") != "backtest", "Backtests cannot activate adapters.", 403
            )
            require(review_job(id)["report"]["promote"], "Evaluation has not passed.")
            for old in db.all("job", j["conversationId"]):
                if old["speaker"] == j["speaker"] and old["active"]:
                    old["active"] = False
                    db.put("job", old)
            j["active"] = True
            db.put("job", j)
            return j

    @app.post("/api/training/jobs/{id}/rollback")
    def rollback(id: str):
        with lock:
            j = get_job(id)
            require(j.get("kind") != "backtest", "Backtests have no adapter.", 403)
            j["active"] = False
            db.put("job", j)
            executor.submit(runtime.clear)
            return j

    dist = ROOT / "web/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


def main():
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7388)
    parser.add_argument(
        "--ephemeral",
        action="store_true",
        help="Use in-memory storage and discard on exit",
    )
    args = parser.parse_args()
    os.umask(0o077)
    uvicorn.run(
        create(Vault() if args.ephemeral else None, args.port),
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
