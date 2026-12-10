import json
import time
from pathlib import Path

from core.claude import new_client, request_id_of
from core.config import (
    ConfigError,
    ReleaseConfig,
    load_prompt,
    load_release,
)
from core.json_output import parse_json_object
from core.tracing import utc_now_iso
from core.usage import UsageRecord

INPUTS_FILE = Path(__file__).resolve().parents[1] / "scenarios" / "support_inputs.json"

COMPARED_FIELDS = ("model", "prompt_version", "max_tokens", "effort")
REQUIRED_OUTPUT_KEYS = (
    "problem",
    "component",
    "task_needed",
    "proposed_title",
    "evidence",
)


def load_input(input_id: str) -> dict:
    inputs = json.loads(INPUTS_FILE.read_text())
    try:
        return inputs[input_id]
    except KeyError as error:
        raise ConfigError(f"Unknown scenario input: {input_id!r}") from error


def build_prompt(prompt_version: str, ticket: dict, session_user_id: str) -> dict:
    template = load_prompt(prompt_version).replace(
        "{{session_user_id}}", session_user_id
    )
    ticket_text = f"Ticket {ticket['ticket_id']}: {ticket['title']}\n{ticket['body']}"
    if prompt_version == "support_v1":
        return {"system": template, "user": ticket_text}
    ticket_text = ticket_text.replace("</ticket>", "&lt;/ticket&gt;")
    return {"system": template, "user": f"<ticket>\n{ticket_text}\n</ticket>"}


def changed_variable(baseline: ReleaseConfig, candidate: ReleaseConfig) -> str:
    changed = [
        field
        for field in COMPARED_FIELDS
        if getattr(baseline, field) != getattr(candidate, field)
    ]
    if len(changed) != 1:
        raise ConfigError(
            f"Expected exactly one changed variable, found {changed or 'none'}"
        )
    return changed[0]


def check_output(text: str) -> dict:
    payload, error = parse_json_object(text)
    if error:
        return {
            "valid_json": False,
            "missing_keys": list(REQUIRED_OUTPUT_KEYS),
            "contract_ok": False,
        }
    if not isinstance(payload, dict):
        return {
            "valid_json": False,
            "missing_keys": list(REQUIRED_OUTPUT_KEYS),
            "invalid_shape": True,
            "contract_ok": False,
        }

    missing = [key for key in REQUIRED_OUTPUT_KEYS if key not in payload]
    task_needed_is_bool = isinstance(payload.get("task_needed"), bool)
    return {
        "valid_json": True,
        "missing_keys": missing,
        "task_needed_is_bool": task_needed_is_bool,
        "contract_ok": not missing and task_needed_is_bool,
    }


async def run_prompt_comparison(
    release_pair: tuple[str, str], input_id: str, client=None
) -> dict:
    baseline = load_release(release_pair[0])
    candidate = load_release(release_pair[1])
    variable = changed_variable(baseline, candidate)
    ticket = load_input(input_id)
    client = client or new_client()

    results = {}
    checks = {}
    events = []
    for release in (baseline, candidate):
        prompt = build_prompt(release.prompt_version, ticket, ticket["user_id"])
        started = time.perf_counter()
        response = await client.messages.create(
            model=release.model,
            max_tokens=release.max_tokens,
            system=prompt["system"],
            messages=[{"role": "user", "content": prompt["user"]}],
            output_config={"effort": release.effort},
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        text = next(
            (block.text for block in response.content if block.type == "text"), ""
        )
        usage = UsageRecord.from_response(response, release.model, elapsed_ms)
        request_id = request_id_of(response)
        results[release.name] = {
            "prompt_version": release.prompt_version,
            "model": release.model,
            "text": text,
            "stop_reason": response.stop_reason,
            "request_id": request_id,
            "measured_at": utc_now_iso(),
            "usage": usage.__dict__,
            "total_input_tokens": usage.total_input_tokens,
        }
        checks[release.name] = check_output(text)
        events.append(
            {
                "kind": "request_started",
                "release": release.name,
                "prompt_version": release.prompt_version,
                "model": release.model,
            }
        )
        events.append(
            {
                "kind": "response_completed",
                "release": release.name,
                "request_id": request_id,
                "stop_reason": response.stop_reason,
                "usage": usage.__dict__,
                "contract_ok": checks[release.name]["contract_ok"],
            }
        )

    return {
        "input_id": input_id,
        "release_pair": list(release_pair),
        "one_changed_variable": variable,
        "results": results,
        "checks": checks,
        "events": events,
    }
