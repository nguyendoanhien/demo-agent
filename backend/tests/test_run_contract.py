import pytest

from core.tracing import AppRun, RunEvidence, RunStateError


def blank_run() -> AppRun:
    return AppRun(
        run_id="run-test",
        scenario_id="prompt-v2",
        release="baseline",
        evidence=RunEvidence(
            run_id="run-test",
            scenario_id="prompt-v2",
            started_at="2026-12-09T00:00:00Z",
            prompt_version="support_v1",
            model="claude-opus-5-5",
        ),
    )


def test_static_inputs_never_populate_model_derived_fields():
    public = blank_run().public()

    assert public["model_response"] is None
    assert public["usage"] == []
    assert public["cost_usd"] is None
    assert public["eval_score"] is None
    assert public["trace"] == []
    assert public["evidence_origin"] is None
    assert public["request_ids"] == []
    assert public["result"] is None
    assert public["started_at"] == "2026-12-09T00:00:00Z"


def test_response_without_request_id_or_origin_is_not_evidence():
    run = blank_run()
    run.evidence.responses.append({"model_response": {"text": "fabricated"}})

    public = run.public()

    assert public["model_response"] is None
    assert public["evidence_origin"] is None


def test_recorded_live_response_populates_derived_fields():
    run = blank_run()

    run.record_response(
        origin="claude_api",
        request_id="req_live_1",
        measured_at="2026-12-09T00:01:00Z",
        model_response={"text": "real answer"},
        usage={"request_id": "req_live_1", "input_tokens": 10, "cost_usd": 0.002},
        eval_score=0.75,
    )

    public = run.public()

    assert public["evidence_origin"] == "claude_api"
    assert public["measured_at"] == "2026-12-09T00:01:00Z"
    assert public["request_ids"] == ["req_live_1"]
    assert public["model_response"] == {"text": "real answer"}
    assert public["usage"][0]["input_tokens"] == 10
    assert public["cost_usd"] == pytest.approx(0.002)
    assert public["eval_score"] == 0.75


def test_unknown_evidence_origin_is_rejected():
    run = blank_run()

    with pytest.raises(ValueError):
        run.record_response(
            origin="manual_guess",
            request_id="req_1",
            measured_at="2026-12-09T00:01:00Z",
        )


def test_run_states_follow_the_declared_transitions():
    run = blank_run()

    with pytest.raises(RunStateError):
        run.transition("succeeded")

    run.transition("running")
    run.transition("awaiting_approval")
    run.transition("running")
    run.transition("succeeded")

    assert run.public()["state"] == "succeeded"


def test_failed_is_terminal_and_never_green():
    run = blank_run()
    run.transition("running")
    run.transition("failed")

    assert run.public()["state"] == "failed"
    with pytest.raises(RunStateError):
        run.transition("succeeded")


def test_denied_approval_blocks_the_run():
    run = blank_run()
    run.transition("running")
    run.transition("awaiting_approval")

    run.deny_approval("user rejected create_task")

    assert run.public()["state"] == "blocked"
    assert "rejected" in run.public()["error"]


def test_unpriced_usage_keeps_cost_null():
    run = blank_run()
    run.record_response(
        origin="claude_api",
        request_id="req_1",
        measured_at="2026-12-09T00:01:00Z",
        usage={"request_id": "req_1", "input_tokens": 10, "cost_usd": None},
    )

    assert run.public()["cost_usd"] is None
