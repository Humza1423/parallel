"""Real model integration, including optional QLoRA. Synthetic data, ephemeral server only."""

import argparse
import json
import random
import time

import httpx

URL = "http://127.0.0.1:7391"
JOBS = "/api/training/jobs"


def fixture():
    """One hundred independent daily threads. New topic combinations in the holdout."""
    places = [
        "park",
        "theatre",
        "cafe",
        "beach",
        "library",
        "market",
        "museum",
        "bakery",
        "studio",
        "station",
    ]
    pairs = [
        ("meet at the {} later?", "yes pls, after class?"),
        ("the {} is closed today", "ahh tomorrow then"),
        ("did you get to the {}?", "just got here! where are u"),
        ("left my bag at the {}", "oh nooo want me to grab it?"),
        ("the {} looks so nice today", "send pics!!"),
        ("i'm running late to the {}", "ur good, i just left"),
        ("bus or walk to the {}?", "walk for sure"),
        ("i might skip the {} tonight", "all good! take it easy"),
        ("want coffee before the {}?", "oat milk pls :)"),
        ("i'll book the {} for six", "perfect see u then"),
    ]
    situations = [(q.format(p), a) for q, a in pairs for p in places]
    random.Random(305).shuffle(situations)
    entries = []
    for day, pair in enumerate(situations):
        for n, line in enumerate(pair):
            entries.append(
                dict(
                    sender_name=["Sam", "Lou"][n],
                    content=line,
                    timestamp_ms=1750000000000 + day * 86400000 + n * 42000,
                )
            )
    return dict(
        participants=[dict(name="Sam"), dict(name="Lou")],
        thread_path="inbox/parallel-test",
        messages=entries[::-1],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=2)
    opts = parser.parse_args()
    client = httpx.Client(base_url=URL, headers={"origin": URL}, timeout=120)
    state = client.get("/api/state").raise_for_status().json()
    if state["persistent"] or not all(c["fictional"] for c in state["conversations"]):
        raise SystemExit("Start a clean ephemeral QA server on port 7391.")

    def send(url, **kw):
        return client.post(url, **kw).raise_for_status().json()

    def wait(jid):
        start = time.monotonic()
        last = None
        while time.monotonic() - start < 3600:
            job = client.get(f"{JOBS}/{jid}").raise_for_status().json()
            if job["status"] not in ("running", "queued"):
                assert job["status"] == "completed", (job["status"], job.get("error"))
                return job, round(time.monotonic() - start, 2)
            p = job.get("progress", {})
            info = (p.get("stage"), p.get("step", 0) // 10)
            if last != info:
                print(p.get("stage"), p.get("step"), p.get("total"), flush=True)
                last = info
            time.sleep(0.5)
        raise TimeoutError

    upload = send(
        "/api/imports/preview",
        files={"file": ("message_1.json", json.dumps(fixture()))},
    )
    cid = send(
        "/api/imports/commit",
        json=dict(
            key=upload["key"],
            self="Sam",
            threadKey=upload["threads"][0]["key"],
            consent=True,
            trainingConsent=opts.train,
        ),
    )["id"]
    try:
        payload = dict(conversationId=cid, speaker="partner")
        budget = dict(limit=opts.limit, repeats=opts.repeats)
        record = {"fixture": "tests/live_backtest.py", "training_enabled": opts.train}
        if opts.train:
            jid = send(JOBS, json=payload)["id"]
            trained, record["train_seconds"] = wait(jid)
            meta = trained["meta"]
            assert (
                meta["parameters"] > 0 and meta["steps"] == 70 and not trained["active"]
            )
            record["training"] = {
                k: meta[k]
                for k in (
                    "steps",
                    "parameters",
                    "supervised_tokens",
                    "base_loss",
                    "validation_loss",
                    "train_loss",
                )
            }
            send(f"{JOBS}/{jid}/evaluate", json=budget)
        else:
            assert client.post(JOBS, json=payload).status_code == 403
            jid = send("/api/backtests", json={**payload, **budget})["id"]
        job, record["eval_seconds"] = wait(jid)
        report = job["report"]
        count = min(15, opts.limit)
        assert report["total"] == count and report["wins"] is None
        assert set(report["modes"]) == (
            {"base", "profile", "retrieval", "adapter"}
            if opts.train
            else {"base", "profile", "retrieval"}
        )
        assert all(
            m["samples"] == count * opts.repeats
            and m["scored_situations"] == count
            and m["bits_per_token"] > 0
            for m in report["modes"].values()
        )
        assert not job["active"] and not report["promote"]
        record["report"] = report
        print(json.dumps(record, allow_nan=False), flush=True)
        endpoint = f"{JOBS}/{jid}/review"
        ballot = client.get(endpoint).raise_for_status().json()
        for _ in range(count):
            pair = ballot["pair"]
            assert set(pair) == {"context", "a", "b", "id"}
            ballot = send(endpoint, json={"id": pair["id"], "choice": "tie"})
        assert ballot["pair"] is None and ballot["report"]["ties"] == count
        assert client.post(f"{JOBS}/{jid}/activate").is_error
        print("Verified blind ballot, tie handling and blocked activation", flush=True)
    finally:
        client.delete("/api/conversations/" + cid).raise_for_status()
        if "jid" in locals():
            assert client.get(f"{JOBS}/{jid}").status_code == 404
        client.close()


if __name__ == "__main__":
    main()
