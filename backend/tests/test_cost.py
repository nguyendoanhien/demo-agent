import asyncio
from types import SimpleNamespace

from demos import cost as cost_demo


class FakeMessages:
    def __init__(self, cache_reads=(120, 0), cache_writes=(0, 120)):
        self.calls = []
        self.cache_reads = cache_reads
        self.cache_writes = cache_writes

    async def create(self, **kwargs):
        index = len(self.calls)
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="answer")],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=10,
                cache_creation_input_tokens=self.cache_writes[index],
                cache_read_input_tokens=self.cache_reads[index],
                output_tokens=20,
            ),
            _request_id=f"req_cache_{index + 1}",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self, **kwargs):
        self.messages = FakeMessages(**kwargs)


def test_cache_pair_keeps_the_prefix_identical_and_varies_only_the_question():
    client = FakeClient()

    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=client
        )
    )

    first, second = client.messages.calls
    assert first["system"] == second["system"]
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert first["messages"][0]["content"] == "Question A"
    assert second["messages"][0]["content"] == "Question B"
    assert result["requests"]["a"]["request_id"] == "req_cache_1"
    assert result["requests"]["b"]["request_id"] == "req_cache_2"


def test_all_four_usage_fields_are_recorded_for_each_call():
    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=FakeClient()
        )
    )

    usage = result["requests"]["a"]["usage"]
    assert usage["input_tokens"] == 10
    assert usage["cache_creation_input_tokens"] == 0
    assert usage["cache_read_input_tokens"] == 120
    assert usage["output_tokens"] == 20
    assert result["requests"]["a"]["total_input_tokens"] == 130


def test_observed_cache_read_is_reported():
    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=FakeClient()
        )
    )

    assert result["cache_observed"] is True


def test_no_cache_hit_is_reported_honestly():
    client = FakeClient(cache_reads=(0, 0), cache_writes=(120, 120))

    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=client
        )
    )

    assert result["cache_observed"] is False
    assert "not observed" in result["note"].lower()


def test_missing_pricing_keeps_cost_null(monkeypatch):
    monkeypatch.setattr(cost_demo, "load_pricing", lambda: None)

    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=FakeClient()
        )
    )

    assert result["requests"]["a"]["cost_usd"] is None
    assert "pricing" in result["requests"]["a"]["cost_reason"].lower()


def test_cache_pair_records_timeline_events():
    result = asyncio.run(
        cost_demo.run_cache_pair(
            "support-policy", "Question A", "Question B", client=FakeClient()
        )
    )

    kinds = [event["kind"] for event in result["events"]]
    assert kinds.count("request_started") == 2
    assert kinds.count("response_completed") == 2
