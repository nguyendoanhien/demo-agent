import asyncio
import json
from types import SimpleNamespace

from core.context import (
    STRATEGIES,
    build_investigation_context,
    compaction_candidates,
    load_investigation_history,
)
from demos import context as context_demo


def history() -> list[dict]:
    return load_investigation_history()


def test_pruning_keeps_required_fields_and_drops_raw_payloads():
    prepared = build_investigation_context("T-2048", history(), "pruned")

    serialized = json.dumps(prepared["history_messages"])
    assert "T-2048" in serialized
    assert "checkout-service" in serialized
    assert "RAW_LOG_PAYLOAD" not in serialized
    assert "RAW_LOG_PAYLOAD" in json.dumps(prepared["full_history"])


def test_task_state_is_never_a_compaction_candidate():
    prepared = build_investigation_context("T-2048", history(), "pruned")

    candidates = compaction_candidates(prepared)

    assert prepared["task_state"]["ticket_id"] == "T-2048"
    assert prepared["task_state"] not in candidates
    assert all("<task_state>" not in json.dumps(message) for message in candidates)


def test_full_history_is_retained_for_every_strategy():
    original = history()

    for strategy in STRATEGIES:
        prepared = build_investigation_context("T-2048", original, strategy)
        assert prepared["full_history"] == original


def test_oversized_history_is_labelled_as_an_input_fixture():
    prepared = build_investigation_context("T-2048", history(), "full")

    assert prepared["input_fixture"] is True
    assert "fixture" in prepared["input_fixture_note"].lower()


class FakeMessages:
    def __init__(self):
        self.count_calls = []
        self.create_calls = []
        self.beta = SimpleNamespace(messages=self)

    async def count_tokens(self, **kwargs):
        self.count_calls.append(kwargs)
        return SimpleNamespace(input_tokens=1234)

    async def create(self, **kwargs):
        self.create_calls.append(kwargs)
        blocks = [
            SimpleNamespace(type="compaction", to_dict=lambda: {"type": "compaction"}),
            SimpleNamespace(type="text", text="Ticket T-2048 affects checkout-service."),
        ]
        return SimpleNamespace(
            content=blocks,
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=40,
            ),
            _request_id="req_context_1",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()
        self.beta = SimpleNamespace(messages=self.messages)


def test_compacted_strategy_uses_the_compaction_beta_and_preserves_blocks():
    client = FakeClient()

    result = asyncio.run(
        context_demo.run_context_scenario("compacted", client=client)
    )

    call = client.messages.create_calls[0]
    assert call["betas"] == ["compact-2026-01-12"]
    assert call["context_management"]["edits"][0]["trigger"]["value"] >= 50_000
    assert "compact_20260112" in str(call["context_management"])
    assert result["content_block_types"] == ["compaction", "text"]
    assert result["request_id"] == "req_context_1"
    assert result["tokens_before"] == 1234
    assert result["retains_ticket_id"] is True
    assert result["usage"]["elapsed_ms"] > 0


def test_full_strategy_does_not_send_compaction_beta():
    client = FakeClient()

    asyncio.run(context_demo.run_context_scenario("full", client=client))

    call = client.messages.create_calls[0]
    assert "betas" not in call
    assert "context_management" not in call


def test_context_records_before_after_and_events():
    result = asyncio.run(
        context_demo.run_context_scenario("compacted", client=FakeClient())
    )

    assert result["tokens_after"] == 100
    assert result["tokens_saved"] == 1134
    assert [event["kind"] for event in result["events"]] == [
        "count_tokens",
        "request_started",
        "response_completed",
        "task_state",
    ]
