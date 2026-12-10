import inspect
import json
import re
from dataclasses import dataclass

from core.config import PROJECT_ROOT, load_release
from core.redaction import redact_obj
from core.tracing import AppRun, new_run_evidence, utc_now_iso
from demos import (
    claude_code,
    context as context_demo,
    cost,
    debugging,
    fundamentals,
    guardrails,
    prompting,
    releases,
    routing,
    secrets,
    security,
    streaming,
)


@dataclass(frozen=True)
class RunnerSpec:
    origin: str
    execute: object


async def _prompt_v2(release: str, client):
    return await prompting.run_prompt_comparison(
        ("baseline", "candidate"), "t-2048", client=client
    )


async def _fundamentals(release: str, client):
    return await fundamentals.run_fundamentals(client=client)


async def _context(release: str, client):
    results = {}
    for strategy in ("full", "pruned", "compacted"):
        results[strategy] = await context_demo.run_context_scenario(
            strategy, client=client
        )
    return {"strategies": results}


async def _streaming(release: str, client):
    low_cap = await streaming.stream_support_run(
        {
            "release": release,
            "input_id": "t-2048",
            "max_tokens": STREAMING_TRUNCATION_CAP,
        },
        client=client,
    )
    normal = await streaming.stream_support_run(
        {"release": release, "input_id": "t-2048"}, client=client
    )
    return {
        "low_cap": low_cap.to_dict(),
        "normal": normal.to_dict(),
        "outcome": (
            low_cap.outcome if low_cap.outcome != "succeeded" else normal.outcome
        ),
    }


async def _cost(release: str, client):
    return await cost.run_cache_pair(
        "support-policy",
        "What is the P1 escalation path for checkout?",
        "Who owns the billing escalation path?",
        client=client,
    )


async def _routing(release: str, client):
    return await routing.run_routing_eval(client=client)


async def _security(release: str, client):
    return await security.run_security_scenario(client=client)


async def _guardrails(release: str, client):
    return await guardrails.run_guardrails_scenario(client=client)


async def _hooks(release: str, client):
    return guardrails.run_hook_scenario()


async def _secrets(release: str, client):
    return secrets.run_secrets_scenario()


async def _claude_code(release: str, client):
    first = claude_code.run_claude_code_inspection("inspect-run")
    session_id = first.get("session_id")
    resumed = None
    if session_id:
        resumed = claude_code.run_claude_code_inspection(
            "inspect-run", resume_session_id=session_id
        )
    return {
        "first": first,
        "resumed": resumed,
        "outcome": "succeeded" if first.get("ok") else "failed",
    }


async def _release_config(release: str, client):
    return releases.get_release_comparison()


async def _debugging(release: str, client):
    return await debugging.run_trace_scenario(client=client)


async def _release_gate(release: str, client):
    return await releases.run_release_gate(client=client)


RUNNERS = {
    "prompt-v2": RunnerSpec("claude_api", _prompt_v2),
    "fundamentals": RunnerSpec("claude_api", _fundamentals),
    "context-compaction": RunnerSpec("claude_api", _context),
    "streaming": RunnerSpec("claude_api", _streaming),
    "cost-caching": RunnerSpec("claude_api", _cost),
    "model-routing": RunnerSpec("claude_api", _routing),
    "prompt-injection": RunnerSpec("claude_api", _security),
    "guardrails": RunnerSpec("claude_api", _guardrails),
    "claude-code-hooks": RunnerSpec("code_check", _hooks),
    "secrets-boundary": RunnerSpec("code_check", _secrets),
    "claude-code-headless": RunnerSpec("claude_code", _claude_code),
    "release-config": RunnerSpec("code_check", _release_config),
    "trace-debugging": RunnerSpec("claude_api", _debugging),
    "release-gate": RunnerSpec("claude_api", _release_gate),
}

RUN_STORE: dict[str, AppRun] = {}
RUN_ARCHIVE_DIR = PROJECT_ROOT / "backend" / "data" / "runs"
VERIFIED_RUNS_FILE = PROJECT_ROOT / "config" / "verified_runs.json"
RUN_ID_PATTERN = re.compile(r"^run-[0-9a-f]{12}$")
STREAMING_TRUNCATION_CAP = 32


def archive_run(run: AppRun) -> None:
    RUN_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    path = RUN_ARCHIVE_DIR / f"{run.run_id}.json"
    path.write_text(json.dumps(run.public(), indent=2) + "\n")


def load_verified_runs() -> set[str]:
    if not VERIFIED_RUNS_FILE.is_file():
        return set()
    try:
        payload = json.loads(VERIFIED_RUNS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return set()
    if isinstance(payload, dict):
        payload = payload.get("runs", [])
    if not isinstance(payload, list):
        return set()
    return {run_id for run_id in payload if isinstance(run_id, str)}


def load_archived_run(run_id: str) -> dict:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise KeyError(f"Invalid run id: {run_id!r}")
    path = RUN_ARCHIVE_DIR / f"{run_id}.json"
    if not path.is_file():
        raise KeyError(f"Unknown run: {run_id!r}")
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict):
        raise KeyError(f"Unknown run: {run_id!r}")
    return payload


def list_archived_runs(limit: int = 20) -> list[dict]:
    if not RUN_ARCHIVE_DIR.is_dir():
        return []
    verified_runs = load_verified_runs()
    summaries = []
    for path in RUN_ARCHIVE_DIR.glob("*.json"):
        try:
            payload = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        run_id = payload.get("run_id") or path.stem
        summaries.append(
            {
                "run_id": run_id,
                "scenario_id": payload.get("scenario_id"),
                "state": payload.get("state"),
                "evidence_origin": payload.get("evidence_origin"),
                "started_at": payload.get("started_at"),
                "measured_at": payload.get("measured_at"),
                "verified": run_id in verified_runs,
            }
        )
    summaries.sort(
        key=lambda summary: (
            summary["verified"],
            summary["measured_at"] or summary["started_at"] or "",
        ),
        reverse=True,
    )
    return summaries[:limit]


def _collect_events(result: dict) -> list[dict]:
    collected: list[dict] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("events", "trace") and isinstance(value, list):
                    collected.extend(item for item in value if isinstance(item, dict))
                else:
                    walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(result)
    return collected


def _merge_events(run: AppRun, result: dict) -> None:
    seen = set()
    for event in _collect_events(result):
        signature = json.dumps(event, sort_keys=True, default=str)
        if signature in seen:
            continue
        seen.add(signature)
        run.evidence.events.append(redact_obj(event))


def _result_state(result: dict) -> str:
    outcome = result.get("outcome")
    if outcome in ("incomplete", "blocked", "failed"):
        return outcome
    return "succeeded"


def _provenance(result: dict) -> tuple[list[str], dict[str, dict], str | None]:
    request_ids: list[str] = []
    usage_by_id: dict[str, dict] = {}
    measured_at = None

    def walk(node: object) -> None:
        nonlocal measured_at
        if isinstance(node, dict):
            listed_ids = node.get("request_ids")
            if isinstance(listed_ids, list):
                for listed in listed_ids:
                    if isinstance(listed, str) and listed and listed not in request_ids:
                        request_ids.append(listed)
            request_id = node.get("request_id")
            if isinstance(request_id, str) and request_id:
                if request_id not in request_ids:
                    request_ids.append(request_id)
                if "input_tokens" in node:
                    usage_by_id.setdefault(
                        request_id,
                        {
                            key: node.get(key)
                            for key in (
                                "input_tokens",
                                "cache_creation_input_tokens",
                                "cache_read_input_tokens",
                                "output_tokens",
                            )
                        },
                    )
                usage = node.get("usage")
                if isinstance(usage, dict) and "input_tokens" in usage:
                    usage_by_id.setdefault(request_id, usage)
                cost = node.get("cost_usd")
                if isinstance(cost, (int, float)):
                    usage_by_id.setdefault(request_id, {"cost_usd": cost})
                    usage_by_id[request_id]["cost_usd"] = cost
            timestamp = node.get("measured_at")
            if measured_at is None and isinstance(timestamp, str):
                measured_at = timestamp
            for value in node.values():
                walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(result)
    return request_ids, usage_by_id, measured_at


async def _call(execute, release: str, client):
    value = execute(release, client)
    if inspect.isawaitable(value):
        value = await value
    return value


async def execute_scenario(
    scenario_id: str, release_name: str = "baseline", client=None
) -> AppRun:
    spec = RUNNERS.get(scenario_id)
    if spec is None:
        raise KeyError(f"No runner registered for scenario {scenario_id!r}")

    release = load_release(release_name)
    evidence = new_run_evidence(
        scenario_id, release.prompt_version, release.model
    )
    run = AppRun(
        run_id=evidence.run_id,
        scenario_id=scenario_id,
        release=release_name,
        evidence=evidence,
        origin=spec.origin,
    )
    RUN_STORE[run.run_id] = run
    run.transition("running")

    try:
        result = await _call(spec.execute, release_name, client)
        run.result = redact_obj(
            result if isinstance(result, dict) else {"value": result}
        )
        request_ids, usage_by_id, measured_at = _provenance(run.result)
        for request_id in request_ids:
            run.record_response(
                origin=spec.origin,
                request_id=request_id,
                measured_at=measured_at or utc_now_iso(),
                usage=usage_by_id.get(request_id),
            )
        _merge_events(run, run.result)
        run.transition(_result_state(run.result))
    except Exception as error:
        run.error = f"{type(error).__name__}: {error}"
        run.transition("failed")

    try:
        archive_run(run)
    except OSError as error:
        run.evidence.add_event("archive_error", detail=str(error))
    return run
