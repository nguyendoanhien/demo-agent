import asyncio
from types import SimpleNamespace

from demos import streaming


def text_delta(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        type="content_block_delta",
        delta=SimpleNamespace(type="text_delta", text=text),
    )


def make_final(stop_reason: str, text: str, request_id: str = "req_stream_1"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=50,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=0,
            output_tokens=8,
        ),
        _request_id=request_id,
        model="claude-opus-5-5",
    )


class FakeStream:
    def __init__(self, events, final, fail_after=None):
        self.events = events
        self.final = final
        self.fail_after = fail_after
        self.request_id = getattr(final, "_request_id", None)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def __aiter__(self):
        for index, event in enumerate(self.events):
            if self.fail_after is not None and index >= self.fail_after:
                raise ConnectionError("stream dropped")
            yield event

    async def get_final_message(self):
        if self.fail_after is not None:
            raise ConnectionError("stream dropped")
        return self.final


class FakeMessages:
    def __init__(self, stream):
        self._stream = stream
        self.calls = []

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        return self._stream


class FakeClient:
    def __init__(self, stream):
        self.messages = FakeMessages(stream)


def run(stream, on_event=None):
    client = FakeClient(stream)
    return asyncio.run(
        streaming.stream_support_run(
            {"release": "baseline", "input_id": "t-2048"},
            on_event=on_event,
            client=client,
        )
    )


def test_complete_stream_commits_the_final_message_once():
    events = [text_delta("Hel"), text_delta("lo")]
    evidence = run(FakeStream(events, make_final("end_turn", "Hello")))

    assert evidence.outcome == "succeeded"
    assert len(evidence.responses) == 1
    assert evidence.responses[0]["model_response"]["text"] == "Hello"


def test_max_tokens_is_http_success_but_run_incomplete():
    events = [text_delta("partial")]
    evidence = run(
        FakeStream(events, make_final("max_tokens", "partial answer")),
    )

    assert evidence.outcome == "incomplete"
    assert evidence.responses == []
    assert "max_tokens" in evidence.events[-1].get("detail", "")


def test_disconnect_does_not_commit_partial_assistant_turn():
    events = [text_delta("par")]
    evidence = run(FakeStream(events, make_final("end_turn", "partial"), fail_after=1))

    assert evidence.outcome in {"failed", "incomplete"}
    assert evidence.responses == []


def test_stream_events_are_forwarded_to_the_callback():
    forwarded = []
    events = [text_delta("a"), text_delta("b")]

    run(FakeStream(events, make_final("end_turn", "ab")), on_event=forwarded.append)

    assert [event.get("text") for event in forwarded] == ["a", "b"]
