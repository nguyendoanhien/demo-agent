import asyncio
from types import SimpleNamespace

from demos import fundamentals


class FakeMessages:
    def __init__(self):
        self.calls = []
        self.count_calls = []

    async def count_tokens(self, **kwargs):
        self.count_calls.append(kwargs)
        text_length = len(str(kwargs.get("messages", ""))) + len(
            str(kwargs.get("system", ""))
        )
        return SimpleNamespace(input_tokens=text_length)

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text="Triage result"),
            ],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=120,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=30,
            ),
            _request_id=f"req_fund_{len(self.calls)}",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_fundamentals_records_block_types_stop_reason_and_usage():
    result = asyncio.run(fundamentals.run_fundamentals(client=FakeClient()))

    response = result["response"]
    assert response["content_block_types"] == ["thinking", "text"]
    assert response["stop_reason"] == "end_turn"
    assert response["usage"]["output_tokens"] == 30
    assert response["request_id"] == "req_fund_1"


def test_fundamentals_compares_two_effort_configurations():
    client = FakeClient()

    result = asyncio.run(fundamentals.run_fundamentals(client=client))

    efforts = [call["output_config"]["effort"] for call in client.messages.calls]
    assert efforts == ["low", "high"]
    assert set(result["effort_comparison"]) == {"low", "high"}


def test_long_context_measures_more_input_tokens_than_short_context():
    result = asyncio.run(fundamentals.run_fundamentals(client=FakeClient()))

    assert result["short_context_tokens"] > 0
    assert result["long_context_tokens"] > result["short_context_tokens"]


def test_fundamentals_records_token_and_response_events():
    result = asyncio.run(fundamentals.run_fundamentals(client=FakeClient()))

    kinds = [event["kind"] for event in result["events"]]
    assert kinds.count("count_tokens") == 2
    assert kinds.count("request_started") == 2
    assert kinds.count("response_completed") == 2
