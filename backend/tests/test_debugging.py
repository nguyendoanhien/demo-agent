from core.tracing import RunEvidence
from demos import debugging


def evidence_with(**overrides) -> RunEvidence:
    evidence = RunEvidence(
        run_id="run-debug",
        scenario_id="trace-debugging",
        started_at="2026-12-09T00:00:00Z",
        prompt_version="support_v2",
        model="claude-opus-5-5",
    )
    evidence.events.append(
        {"kind": "request", "request_id": "req_1", "model": "claude-opus-5-5"}
    )
    evidence.responses.append(
        {
            "origin": "claude_api",
            "request_id": "req_1",
            "measured_at": "2026-12-09T00:00:01Z",
            "model_response": {
                "content_block_types": ["text"],
                "stop_reason": overrides.get("stop_reason", "end_turn"),
                "text": "result",
            },
        }
    )
    evidence.outcome = overrides.get("outcome", "succeeded")
    for event in overrides.get("events", []):
        evidence.events.append(event)
    return evidence


def test_trace_is_chronological_and_links_request_id_and_stop_reason():
    evidence = evidence_with()

    trace = debugging.build_trace(evidence)

    assert trace[0]["kind"] == "request"
    assert trace[0]["request_id"] == "req_1"
    assert trace[-1]["stop_reason"] == "end_turn"
    assert trace[-1]["content_block_types"] == ["text"]


def test_trace_redacts_credentials():
    evidence = evidence_with()
    evidence.events.append({"kind": "note", "detail": "sk-ant-api03-abcdefghijkl"})

    serialized = str(debugging.build_trace(evidence))

    assert "sk-ant" not in serialized


def test_classifies_request_failure():
    evidence = evidence_with(
        outcome="failed", events=[{"kind": "api_error", "category": "rate_limit"}]
    )

    assert debugging.diagnose_run(evidence)["failure_class"] == "request_failed"


def test_classifies_early_stop():
    evidence = evidence_with(outcome="incomplete", stop_reason="max_tokens")

    assert debugging.diagnose_run(evidence)["failure_class"] == "stopped_early"


def test_classifies_a_stream_error_as_a_request_failure():
    evidence = evidence_with(
        outcome="failed", events=[{"kind": "stream_error", "detail": "ConnectionError"}]
    )

    assert debugging.diagnose_run(evidence)["failure_class"] == "request_failed"


def test_classifies_tool_failure():
    evidence = evidence_with(
        events=[{"kind": "tool_result", "tool_use_id": "tu_1", "is_error": True}]
    )

    assert debugging.diagnose_run(evidence)["failure_class"] == "tool_failed"


def test_classifies_valid_but_wrong_output():
    evidence = evidence_with()
    evidence.responses[0]["eval_score"] = 0.0

    assert debugging.diagnose_run(evidence)["failure_class"] == "valid_but_wrong"


def test_healthy_run_is_not_misclassified():
    evidence = evidence_with()

    assert debugging.diagnose_run(evidence)["failure_class"] == "healthy"


def test_corrected_config_raises_max_tokens_without_exceeding_cap():
    corrected = debugging.corrected_config(max_tokens=64, cap=256)

    assert corrected["max_tokens"] == 256
    assert corrected["reason"] == "raised max_tokens after a max_tokens stop"
