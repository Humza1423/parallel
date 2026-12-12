"""Verify source text is blocked even if a model splits a quote across bubbles."""

import pytest

import simulation as sim
from examples import examples
from history import Memory


def test_filter_typography_boundaries_and_short_expressions():
    source = sim.SourceIndex(
        [
            {"text": "Mine, mine, ALL mine."},
            {"text": "Zero one two three four five six seven eight nine ten"},
            {"text": "ok cool"},
        ]
    )
    assert source.matches(["well MINE, mine", "ALL mine!"])
    assert source.matches(["one two three four five six seven eight"])
    assert not source.matches(["someone two three four five six seven eight"])
    assert not source.matches(["ok cool"])
    with pytest.raises(sim.QuotedSource):
        sim.validate_response("mine mine all mine", source, [], 1)


def test_one_lane_retries_without_retrieved_messages(monkeypatch):
    rows = next(examples())["messages"]
    memory = Memory(rows, semantic=False)
    prompts = []

    def generate(model, tok, batch, check):
        prompts.append(batch)
        for i, _ in enumerate(batch):
            line = (
                "me and that pigeon have a bond now"
                if len(prompts) == 1 and i == 1
                else "still up for saturday?"
            )
            if len(prompts) == 3:
                line = "what time?"
            yield i, line, 10, 5

    runtime = sim.Runtime()
    monkeypatch.setattr(runtime, "weights", lambda *_: (None, None))
    monkeypatch.setattr(sim, "generate", generate)
    run = dict(
        branches=[dict(messages=[], status="queued") for _ in range(3)],
        styles=sim.STYLES,
        draft="",
        topic="",
        turns=2,
    )
    runtime.simulate(run, memory, rows, {}, lambda: None, lambda: None)
    assert run["status"] == "completed"
    assert [len(p) for p in prompts] == [3, 1, 3]
    assert "your_writing" in prompts[0][1][0]["content"]
    assert "your_writing" not in prompts[1][0][0]["content"]
    assert run["branches"][1]["evidence"]["1"]["examples"] == []
    assert run["metrics"]["rejectedCopies"] == 1
    assert "pigeon" not in str(run["branches"])


def test_live_run_retains_its_own_seed_even_after_backtest(monkeypatch):
    rows = next(examples())["messages"]
    memory = Memory(rows, semantic=False)
    seeds = iter((12001, 48201))
    monkeypatch.setattr(sim.secrets, "randbits", lambda bits: next(seeds))
    runtime = sim.Runtime()
    monkeypatch.setattr(runtime, "weights", lambda *_: (None, None))
    observed = []

    def sample(model, tok, batch, check):
        observed.append({p.sampling_seed for p in batch})
        for i, _ in enumerate(batch):
            yield i, "late lunch?" if len(observed) % 2 else "sure!", 5, 2

    monkeypatch.setattr(sim, "generate", sample)
    for seed in (12001, 48201):
        run = dict(
            branches=[dict(messages=[], status="queued") for _ in range(3)],
            styles=sim.STYLES,
            draft="",
            topic="",
            turns=2,
        )
        runtime.simulate(run, memory, rows, {}, lambda: None, lambda: None)
        assert run["samplingSeed"] == seed
    assert observed == [{12003}, {12005}, {48203}, {48205}]
    assert (
        sim.build_prompt(rows, None, "partner", [], mode="base").sampling_seed is None
    )
