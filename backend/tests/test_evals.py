import asyncio
import json
from types import SimpleNamespace

import pytest

from core import evals
from demos import routing


def answer_for(prompt: str, model: str) -> str:
    if model != "candidate-b":
        return "not json at all"
    if "T-2048" in prompt:
        return json.dumps({"component": "checkout-service", "task_needed": True})
    if "T-3001" in prompt:
        return json.dumps({"component": "billing-service", "task_needed": False})
    return json.dumps({"component": "search-service", "task_needed": True})


class FakeMessages:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("simulated API failure")
        prompt = kwargs["messages"][0]["content"]
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=answer_for(prompt, kwargs["model"]))],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=25,
            ),
            _request_id=f"req_eval_{len(self.calls)}",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self, fail=False):
        self.messages = FakeMessages(fail=fail)


CANDIDATES = [
    {"model": "candidate-a", "effort": "low"},
    {"model": "candidate-b", "effort": "low"},
]


def test_non_object_json_fails_grading_without_crashing():
    grade = evals.grade_case(
        '[{"component": "x"}]',
        {"expected_component": "x", "expected_task_needed": True},
    )

    assert grade["passed"] is False
    assert grade["reasons"] == ["invalid_shape"]


def test_compare_candidates_counts_measured_passes():
    report = asyncio.run(
        evals.compare_candidates("support-v1", CANDIDATES, client=FakeClient())
    )

    by_model = {candidate["model"]: candidate for candidate in report["candidates"]}
    assert by_model["candidate-a"]["passed"] == 0
    assert by_model["candidate-b"]["passed"] == 3
    assert by_model["candidate-b"]["total"] == 3
    assert by_model["candidate-b"]["completed"] == 3
    assert by_model["candidate-b"]["usage"]["input_tokens"] == 300


def test_zero_completed_tasks_keeps_cost_per_task_none():
    report = asyncio.run(
        evals.compare_candidates(
            "support-v1", CANDIDATES, client=FakeClient(fail=True)
        )
    )

    for candidate in report["candidates"]:
        assert candidate["completed"] == 0
        assert candidate["cost_per_completed_task"] is None


def test_missing_pricing_keeps_cost_null(monkeypatch):
    monkeypatch.setattr(evals, "load_pricing", lambda: None)

    report = asyncio.run(
        evals.compare_candidates("support-v1", CANDIDATES, client=FakeClient())
    )

    for candidate in report["candidates"]:
        assert candidate["cost_usd"] is None
        assert "pricing" in candidate["cost_reason"].lower()


def test_call_cap_rejects_oversized_comparisons():
    oversized = [
        {"model": "a", "effort": "low"},
        {"model": "b", "effort": "low"},
        {"model": "c", "effort": "low"},
    ]

    with pytest.raises(ValueError):
        asyncio.run(
            evals.compare_candidates("support-v1", oversized, client=FakeClient())
        )


def test_route_task_selects_the_measured_winner_not_a_tier_name():
    weak = {
        "model": "expensive-tier",
        "effort": "high",
        "passed": 1,
        "total": 3,
        "completed": 3,
        "cost_per_completed_task": 0.01,
        "usage": {"input_tokens": 100},
    }
    strong = {
        "model": "cheap-tier",
        "effort": "low",
        "passed": 3,
        "total": 3,
        "completed": 3,
        "cost_per_completed_task": 0.02,
        "usage": {"input_tokens": 300},
    }

    report_id = evals.store_measurement_report({"candidates": [weak, strong]})
    route = evals.route_task(report_id)

    assert route["selected"]["model"] == "cheap-tier"

    reversed_id = evals.store_measurement_report({"candidates": [strong, weak]})
    assert evals.route_task(reversed_id)["selected"]["model"] == "cheap-tier"

    weak["passed"] = 3
    strong["passed"] = 1
    flipped_id = evals.store_measurement_report({"candidates": [weak, strong]})
    assert evals.route_task(flipped_id)["selected"]["model"] == "expensive-tier"


def test_routing_eval_routes_the_measured_candidate(monkeypatch):
    monkeypatch.setattr(routing, "load_candidates", lambda: CANDIDATES)

    result = asyncio.run(
        routing.run_routing_eval(client=FakeClient())
    )

    assert result["route"]["selected"]["model"] == "candidate-b"
    assert result["report"]["candidates"]


def test_route_task_returns_no_selection_below_the_quality_floor():
    report_id = evals.store_measurement_report(
        {
            "candidates": [
                {
                    "model": "haiku",
                    "effort": "low",
                    "passed": 2,
                    "total": 3,
                    "completed": 3,
                    "cost_per_completed_task": 0.001,
                    "usage": {"input_tokens": 100},
                }
            ]
        }
    )

    route = evals.route_task(report_id)

    assert route["selected"] is None
    assert "pass floor" in route["reason"]


def test_route_task_picks_the_cheapest_candidate_that_passes():
    first = {
        "model": "expensive",
        "effort": "high",
        "passed": 3,
        "total": 3,
        "completed": 3,
        "cost_per_completed_task": 0.02,
        "usage": {"input_tokens": 300},
    }
    second = {
        "model": "cheap",
        "effort": "low",
        "passed": 3,
        "total": 3,
        "completed": 3,
        "cost_per_completed_task": 0.01,
        "usage": {"input_tokens": 300},
    }
    report_id = evals.store_measurement_report({"candidates": [first, second]})

    route = evals.route_task(report_id)

    assert route["selected"]["model"] == "cheap"
