import hashlib
import json
import math
import time
import uuid
from pathlib import Path

from core.claude import new_client, request_id_of
from core.config import load_pricing, load_prompt, load_release
from core.json_output import parse_json_object
from core.tracing import utc_now_iso

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "scenarios"
EVAL_SETS = {"support-v1": SCENARIOS_DIR / "eval_support_v1.json"}
MAX_EVAL_CALLS = 6
EVAL_MAX_TOKENS = 2048
QUALITY_FLOOR = 1.0

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "component": {"type": "string"},
        "task_needed": {"type": "boolean"},
    },
    "required": ["component", "task_needed"],
    "additionalProperties": False,
}

MEASUREMENT_REPORTS: dict[str, dict] = {}


def load_eval_set(eval_set_id: str) -> dict:
    path = EVAL_SETS.get(eval_set_id)
    if path is None or not path.is_file():
        raise ValueError(f"Unknown eval set: {eval_set_id!r}")
    return json.loads(path.read_text())


def grade_case(text: str, case: dict) -> dict:
    payload, error = parse_json_object(text)
    if error:
        return {"passed": False, "reasons": ["invalid_json"]}
    if not isinstance(payload, dict):
        return {"passed": False, "reasons": ["invalid_shape"]}

    reasons = []
    if payload.get("component") != case["expected_component"]:
        reasons.append("component_mismatch")
    if payload.get("task_needed") is not case["expected_task_needed"]:
        reasons.append("task_needed_mismatch")
    return {"passed": not reasons, "reasons": reasons}


def store_measurement_report(report: dict) -> str:
    report_id = f"measurement-{uuid.uuid4().hex[:10]}"
    MEASUREMENT_REPORTS[report_id] = report
    return report_id


def route_task(report_id: str, min_pass_rate: float = QUALITY_FLOOR) -> dict:
    if not 0 <= min_pass_rate <= 1:
        raise ValueError("min_pass_rate must be between 0 and 1")
    report = MEASUREMENT_REPORTS.get(report_id)
    if report is None:
        raise KeyError(f"Unknown measurement report: {report_id!r}")

    def pass_rate(candidate: dict) -> float:
        total = candidate.get("total") or 0
        passed = candidate.get("passed") or 0
        return passed / total if total else 0.0

    def tokens(candidate: dict) -> int:
        usage = candidate.get("usage") or {}
        return (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)

    eligible = [
        candidate
        for candidate in report["candidates"]
        if pass_rate(candidate) >= min_pass_rate
    ]
    if not eligible:
        return {
            "report_id": report_id,
            "selected": None,
            "reason": (
                f"no candidate clears the {min_pass_rate:.2f} pass floor; "
                "keep the pinned baseline"
            ),
            "quality_floor": min_pass_rate,
            "measurements": {
                "best_pass_rate": max(
                    (pass_rate(candidate) for candidate in report["candidates"]),
                    default=0.0,
                )
            },
        }

    best = min(
        eligible,
        key=lambda candidate: (
            candidate.get("cost_per_completed_task")
            if candidate.get("cost_per_completed_task") is not None
            else math.inf,
            candidate.get("elapsed_ms")
            if candidate.get("elapsed_ms") is not None
            else math.inf,
            tokens(candidate),
        ),
    )
    return {
        "report_id": report_id,
        "selected": {"model": best["model"], "effort": best.get("effort")},
        "reason": (
            f"passes the {min_pass_rate:.2f} quality floor; lowest measured cost "
            "per completed task, then lower latency and fewer tokens"
        ),
        "quality_floor": min_pass_rate,
        "measurements": {
            "pass_rate": pass_rate(best),
            "cost_per_completed_task": best.get("cost_per_completed_task"),
        },
    }


async def compare_candidates(
    eval_set_id: str, candidate_configs: list[dict], client=None
) -> dict:
    eval_set = load_eval_set(eval_set_id)
    cases = eval_set["cases"]
    planned_calls = len(candidate_configs) * len(cases)
    if planned_calls > MAX_EVAL_CALLS:
        raise ValueError(
            f"Comparison needs {planned_calls} calls; cap is {MAX_EVAL_CALLS}"
        )

    pricing = load_pricing()
    client = client or new_client()
    candidates = []

    for candidate in candidate_configs:
        usage_totals = {
            "input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            "output_tokens": 0,
        }
        passed = 0
        completed = 0
        cost_total = 0.0
        cost_known = pricing is not None
        cost_reason = "" if pricing is not None else "pricing not configured"
        failures = []
        request_ids = []
        started = time.perf_counter()

        for case in cases:
            try:
                response = await client.messages.create(
                    model=candidate["model"],
                    max_tokens=EVAL_MAX_TOKENS,
                    system=eval_set["system"],
                    messages=[{"role": "user", "content": case["ticket"]}],
                    output_config={
                        "effort": candidate["effort"],
                        "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
                    },
                )
            except Exception as error:
                failures.append(
                    {"case_id": case["id"], "error": type(error).__name__}
                )
                continue

            completed += 1
            request_ids.append(request_id_of(response))
            usage = response.usage
            usage_totals["input_tokens"] += usage.input_tokens or 0
            usage_totals["cache_creation_input_tokens"] += (
                usage.cache_creation_input_tokens or 0
            )
            usage_totals["cache_read_input_tokens"] += (
                usage.cache_read_input_tokens or 0
            )
            usage_totals["output_tokens"] += usage.output_tokens or 0

            text = "".join(
                block.text for block in response.content if block.type == "text"
            )
            grade = grade_case(text, case)
            if grade["passed"]:
                passed += 1
            else:
                failures.append(
                    {"case_id": case["id"], "reasons": grade["reasons"]}
                )

            if pricing is not None:
                rates = pricing.get("models", {}).get(candidate["model"])
                if rates is None:
                    cost_known = False
                    cost_reason = f"no configured price for model {candidate['model']}"
                else:
                    cost_total += (
                        (usage.input_tokens or 0) * rates["input"]
                        + (usage.cache_creation_input_tokens or 0) * rates["cache_write"]
                        + (usage.cache_read_input_tokens or 0) * rates["cache_read"]
                        + (usage.output_tokens or 0) * rates["output"]
                    ) / 1_000_000

        elapsed_ms = (time.perf_counter() - started) * 1000
        usage_totals["total_input_tokens"] = (
            usage_totals["input_tokens"]
            + usage_totals["cache_creation_input_tokens"]
            + usage_totals["cache_read_input_tokens"]
        )
        candidates.append(
            {
                "model": candidate["model"],
                "effort": candidate["effort"],
                "passed": passed,
                "total": len(cases),
                "completed": completed,
                "failures": failures,
                "usage": usage_totals,
                "elapsed_ms": round(elapsed_ms, 1),
                "request_ids": request_ids,
                "cost_usd": cost_total if cost_known else None,
                "cost_reason": "" if cost_known else cost_reason,
                "cost_per_completed_task": (
                    cost_total / completed
                    if cost_known and completed > 0
                    else None
                ),
            }
        )

    return {
        "eval_set_id": eval_set_id,
        "measured_at": utc_now_iso(),
        "candidates": candidates,
    }


async def evaluate_release(
    release_name: str, eval_set_id: str, client=None
) -> dict:
    release = load_release(release_name)
    eval_set = load_eval_set(eval_set_id)
    pricing = load_pricing()
    client = client or new_client()

    prompt_text = load_prompt(release.prompt_version).replace(
        "{{session_user_id}}", "u-101"
    )
    system = f"{eval_set['system']}\n\nSupport-agent instructions:\n{prompt_text}"

    usage_totals = {
        "input_tokens": 0,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
        "output_tokens": 0,
    }
    cost_total = 0.0
    cost_known = pricing is not None
    cost_reason = "" if cost_known else "pricing not configured"
    cases = []
    request_ids = []
    started = time.perf_counter()

    for case in eval_set["cases"]:
        response = await client.messages.create(
            model=release.model,
            max_tokens=release.max_tokens,
            system=system,
            messages=[{"role": "user", "content": case["ticket"]}],
            output_config={
                "effort": release.effort,
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
        )
        usage = response.usage
        usage_totals["input_tokens"] += usage.input_tokens or 0
        usage_totals["cache_creation_input_tokens"] += (
            usage.cache_creation_input_tokens or 0
        )
        usage_totals["cache_read_input_tokens"] += (
            usage.cache_read_input_tokens or 0
        )
        usage_totals["output_tokens"] += usage.output_tokens or 0

        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        grade = grade_case(text, case)
        request_id = request_id_of(response)
        request_ids.append(request_id)

        case_cost = None
        if pricing is not None:
            rates = pricing.get("models", {}).get(release.model)
            if rates is None:
                cost_known = False
                cost_reason = f"no configured price for model {release.model}"
            else:
                case_cost = (
                    (usage.input_tokens or 0) * rates["input"]
                    + (usage.cache_creation_input_tokens or 0) * rates["cache_write"]
                    + (usage.cache_read_input_tokens or 0) * rates["cache_read"]
                    + (usage.output_tokens or 0) * rates["output"]
                ) / 1_000_000
                cost_total += case_cost

        cases.append(
            {
                "case_id": case["id"],
                "passed": grade["passed"],
                "reasons": grade["reasons"],
                "request_id": request_id,
                "cost_usd": case_cost,
            }
        )

    elapsed_ms = (time.perf_counter() - started) * 1000
    passed = sum(1 for case in cases if case["passed"])
    usage_totals["total_input_tokens"] = (
        usage_totals["input_tokens"]
        + usage_totals["cache_creation_input_tokens"]
        + usage_totals["cache_read_input_tokens"]
    )
    return {
        "release": release.name,
        "model": release.model,
        "prompt_version": release.prompt_version,
        "effort": release.effort,
        "eval_set_id": eval_set_id,
        "measured_at": utc_now_iso(),
        "passed": passed,
        "total": len(cases),
        "completed": len(cases),
        "cases": cases,
        "request_ids": request_ids,
        "usage": usage_totals,
        "elapsed_ms": round(elapsed_ms, 1),
        "cost_usd": cost_total if cost_known else None,
        "cost_reason": "" if cost_known else cost_reason,
        "cost_per_completed_task": (
            cost_total / len(cases) if cost_known and cases else None
        ),
    }


def evaluate_gate(
    baseline_report: dict, candidate_report: dict, thresholds: dict
) -> dict:
    floor = thresholds.get("min_pass_rate")
    if not isinstance(floor, (int, float)) or not 0 <= floor <= 1:
        raise ValueError("min_pass_rate must be between 0 and 1")

    candidate_total = candidate_report.get("total") or 0
    baseline_total = baseline_report.get("total") or 0
    candidate_rate = (
        candidate_report.get("passed", 0) / candidate_total
        if candidate_total
        else 0.0
    )
    baseline_rate = (
        baseline_report.get("passed", 0) / baseline_total
        if baseline_total
        else 0.0
    )

    reasons = []
    if candidate_rate < floor:
        reasons.append(
            f"candidate pass rate {candidate_rate:.2f} is below the floor {floor:.2f}"
        )
    if candidate_rate < baseline_rate:
        reasons.append(
            f"candidate pass rate {candidate_rate:.2f} is below baseline {baseline_rate:.2f}"
        )
    failed_cases = [
        case["case_id"] for case in candidate_report.get("cases", []) if not case["passed"]
    ]
    if failed_cases:
        reasons.append(f"failed cases: {', '.join(failed_cases)}")

    cost_ceiling = thresholds.get("max_cost_per_completed_task")
    if cost_ceiling is not None:
        measured_cost = candidate_report.get("cost_per_completed_task")
        if measured_cost is None:
            reasons.append("cost ceiling configured but candidate cost is not measured")
        elif measured_cost > cost_ceiling:
            reasons.append(
                f"cost per completed task {measured_cost:.6f} exceeds ceiling {cost_ceiling:.6f}"
            )

    latency_ceiling = thresholds.get("max_elapsed_ms")
    if latency_ceiling is not None:
        measured_latency = candidate_report.get("elapsed_ms")
        if measured_latency is None:
            reasons.append("latency ceiling configured but latency is not measured")
        elif measured_latency > latency_ceiling:
            reasons.append(
                f"elapsed {measured_latency}ms exceeds ceiling {latency_ceiling}ms"
            )

    return {
        "decision": "promote" if not reasons else "hold",
        "candidate_release": candidate_report.get("release"),
        "baseline_release": baseline_report.get("release"),
        "reasons": reasons,
        "comparison_policy": (
            "candidate pass rate >= floor; equality passes; candidate must not "
            "fall below baseline"
        ),
        "quality": {
            "candidate_pass_rate": candidate_rate,
            "baseline_pass_rate": baseline_rate,
            "floor": floor,
        },
        "cost": {
            "candidate_cost_per_completed_task": candidate_report.get(
                "cost_per_completed_task"
            ),
            "ceiling": cost_ceiling,
        },
        "latency": {
            "candidate_elapsed_ms": candidate_report.get("elapsed_ms"),
            "ceiling": latency_ceiling,
        },
        "thresholds": thresholds,
        "measured_at": utc_now_iso(),
        "local_only": True,
        "note": (
            "Local eval gate and canary simulation only; no production traffic, "
            "deployment or real canary share is claimed."
        ),
    }


def select_canary(request_key: str, canary_percent: int = 10) -> dict:
    if not 0 <= canary_percent <= 100:
        raise ValueError("canary_percent must be between 0 and 100")

    digest = hashlib.sha256(request_key.encode()).hexdigest()
    bucket = int(digest[:8], 16) % 100
    return {
        "request_key": request_key,
        "bucket": bucket,
        "canary_percent": canary_percent,
        "assignment": "canary" if bucket < canary_percent else "baseline",
        "label": "local canary simulation",
        "note": "deterministic local demo assignment; not production traffic",
    }
