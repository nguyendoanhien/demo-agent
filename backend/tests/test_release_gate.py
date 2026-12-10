import asyncio
import json
from types import SimpleNamespace

import pytest

from core import evals
from core.config import load_release
from demos import releases

THRESHOLDS = {
    "min_pass_rate": 1.0,
    "max_cost_per_completed_task": None,
    "max_elapsed_ms": None,
}


def make_report(release: str, passed: int, total: int, cost=None, elapsed_ms=100):
    cases = [
        {
            "case_id": f"case-{index + 1}",
            "passed": index < passed,
            "reasons": [] if index < passed else ["component_mismatch"],
        }
        for index in range(total)
    ]
    return {
        "release": release,
        "model": "claude-opus-5-5",
        "prompt_version": f"support_{release}",
        "effort": "medium",
        "eval_set_id": "support-v1",
        "passed": passed,
        "total": total,
        "completed": total,
        "cost_per_completed_task": cost,
        "elapsed_ms": elapsed_ms,
        "cases": cases,
        "usage": {},
    }


class FakeMessages:
    def __init__(self):
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        prompt = kwargs["messages"][0]["content"]
        if "T-2048" in prompt:
            answer = {"component": "checkout-service", "task_needed": True}
        elif "T-3001" in prompt:
            answer = {"component": "billing-service", "task_needed": False}
        else:
            answer = {"component": "search-service", "task_needed": True}
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=json.dumps(answer))],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=80,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=20,
            ),
            _request_id=f"req_release_{len(self.calls)}",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_evaluate_release_links_every_case_to_a_request_id():
    report = asyncio.run(
        evals.evaluate_release("candidate", "support-v1", client=FakeClient())
    )

    assert report["release"] == "candidate"
    assert report["prompt_version"] == "support_v2"
    assert report["passed"] == 3
    assert len(report["cases"]) == 3
    assert all(case["request_id"] for case in report["cases"])


def test_failed_case_blocks_promotion():
    baseline = make_report("baseline", 3, 3)
    candidate = make_report("candidate", 2, 3)

    decision = evals.evaluate_gate(baseline, candidate, THRESHOLDS)

    assert decision["decision"] == "hold"
    assert any("case-3" in reason for reason in decision["reasons"])


def test_threshold_equality_passes_and_policy_is_explicit():
    baseline = make_report("baseline", 3, 3)
    candidate = make_report("candidate", 3, 3)

    decision = evals.evaluate_gate(baseline, candidate, THRESHOLDS)

    assert decision["decision"] == "promote"
    assert "equality" in decision["comparison_policy"].lower()


def test_candidate_below_baseline_is_held_even_above_the_floor():
    baseline = make_report("baseline", 3, 3)
    candidate = make_report("candidate", 2, 3)
    floor = {**THRESHOLDS, "min_pass_rate": 0.5}

    decision = evals.evaluate_gate(baseline, candidate, floor)

    assert decision["decision"] == "hold"
    assert any("baseline" in reason for reason in decision["reasons"])


def test_cost_ceiling_blocks_a_passing_candidate():
    baseline = make_report("baseline", 3, 3)
    candidate = make_report("candidate", 3, 3, cost=0.02)
    thresholds = {**THRESHOLDS, "max_cost_per_completed_task": 0.01}

    decision = evals.evaluate_gate(baseline, candidate, thresholds)

    assert decision["decision"] == "hold"
    assert any("cost" in reason.lower() for reason in decision["reasons"])


def test_missing_measured_cost_holds_when_a_ceiling_is_configured():
    baseline = make_report("baseline", 3, 3)
    candidate = make_report("candidate", 3, 3, cost=None)
    thresholds = {**THRESHOLDS, "max_cost_per_completed_task": 0.01}

    decision = evals.evaluate_gate(baseline, candidate, thresholds)

    assert decision["decision"] == "hold"
    assert any("not measured" in reason for reason in decision["reasons"])


def test_canary_assignment_is_stable_and_labelled_local():
    first = evals.select_canary("u-101")
    second = evals.select_canary("u-101")

    assert first["assignment"] == second["assignment"]
    assert first["bucket"] == second["bucket"]
    assert first["label"] == "local canary simulation"


def test_failed_gate_cannot_change_the_release_pointer(monkeypatch, tmp_path):
    monkeypatch.setattr(releases, "POINTER_FILE", tmp_path / "pointer.json")
    monkeypatch.setattr(releases, "GATE_FILE", tmp_path / "gate.json")
    decision = evals.evaluate_gate(
        make_report("baseline", 3, 3), make_report("candidate", 1, 3), THRESHOLDS
    )

    result = releases.apply_gate_decision(decision)

    assert result["applied"] is False
    assert releases.get_active_release() == "baseline"


def test_promoted_gate_moves_the_pin_and_rollback_restores_baseline(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(releases, "POINTER_FILE", tmp_path / "pointer.json")
    monkeypatch.setattr(releases, "GATE_FILE", tmp_path / "gate.json")
    baseline_before = load_release("baseline")

    decision = evals.evaluate_gate(
        make_report("baseline", 3, 3), make_report("candidate", 3, 3), THRESHOLDS
    )
    result = releases.apply_gate_decision(decision)

    assert result["applied"] is True
    assert releases.get_active_release() == "candidate"
    assert releases.get_release_comparison()["gate_status"]["decision"] == "promote"

    releases.rollback_release()

    assert releases.get_active_release() == "baseline"
    assert load_release("baseline") == baseline_before


def test_gate_decision_never_claims_a_deployment():
    decision = evals.evaluate_gate(
        make_report("baseline", 3, 3), make_report("candidate", 3, 3), THRESHOLDS
    )

    assert decision["local_only"] is True
    assert "no production" in decision["note"].lower()


def test_unknown_floor_or_bad_canary_percent_is_rejected():
    with pytest.raises(ValueError):
        evals.select_canary("u-101", canary_percent=101)

    with pytest.raises(ValueError):
        evals.evaluate_gate(
            make_report("baseline", 3, 3),
            make_report("candidate", 3, 3),
            {**THRESHOLDS, "min_pass_rate": 1.5},
        )


def test_release_gate_includes_a_local_canary(monkeypatch, tmp_path):
    monkeypatch.setattr(releases, "GATE_FILE", tmp_path / "gate.json")

    result = asyncio.run(releases.run_release_gate(client=FakeClient()))

    assert result["decision"]["decision"] == "promote"
    assert result["canary"]["label"] == "local canary simulation"
    assert any(event["kind"] == "canary" for event in result["events"])
