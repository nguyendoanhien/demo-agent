import json
from dataclasses import asdict
from pathlib import Path

from core.config import PROJECT_ROOT, RELEASES, load_release
from core.evals import QUALITY_FLOOR, evaluate_gate, evaluate_release, select_canary
from core.tracing import utc_now_iso

DATA_DIR = PROJECT_ROOT / "backend" / "data"
POINTER_FILE = DATA_DIR / "release_pointer.json"
GATE_FILE = DATA_DIR / "gate_status.json"

DEFAULT_POINTER = {"active": "baseline", "previous": None}
DEFAULT_THRESHOLDS = {
    "min_pass_rate": QUALITY_FLOOR,
    "max_cost_per_completed_task": None,
    "max_elapsed_ms": None,
}


def _read_json(path: Path, default: dict | None) -> dict | None:
    if not path.is_file():
        return default
    return json.loads(path.read_text())


def _write_pointer(pointer: dict) -> None:
    POINTER_FILE.parent.mkdir(parents=True, exist_ok=True)
    POINTER_FILE.write_text(json.dumps(pointer, indent=2) + "\n")


def get_pointer() -> dict:
    pointer = _read_json(POINTER_FILE, DEFAULT_POINTER) or DEFAULT_POINTER
    if pointer.get("active") not in RELEASES:
        return dict(DEFAULT_POINTER)
    return pointer


def get_active_release() -> str:
    return get_pointer()["active"]


def promote_release(name: str) -> dict:
    if name not in RELEASES:
        raise ValueError(f"Unknown release: {name!r}")

    pointer = get_pointer()
    if pointer["active"] == name:
        return {**pointer, "audit_event": "release_unchanged"}

    new_pointer = {
        "active": name,
        "previous": pointer["active"],
        "updated_at": utc_now_iso(),
    }
    _write_pointer(new_pointer)
    return {**new_pointer, "audit_event": "release_promoted"}


def rollback_release() -> dict:
    pointer = get_pointer()
    previous = pointer.get("previous") or "baseline"
    if previous == pointer["active"]:
        return {**pointer, "audit_event": "release_unchanged"}

    new_pointer = {
        "active": previous,
        "previous": pointer["active"],
        "updated_at": utc_now_iso(),
    }
    _write_pointer(new_pointer)
    return {**new_pointer, "audit_event": "release_rolled_back"}


def get_release_comparison() -> dict:
    gate = _read_json(GATE_FILE, None)
    baseline = asdict(load_release("baseline"))
    candidate = asdict(load_release("candidate"))
    pointer = get_pointer()
    gate_status = gate or {"status": "not_run"}
    return {
        "baseline": baseline,
        "candidate": candidate,
        "active_release": get_active_release(),
        "pointer": pointer,
        "gate_status": gate_status,
        "events": [
            {
                "kind": "config_loaded",
                "baseline_model": baseline["model"],
                "baseline_prompt": baseline["prompt_version"],
                "candidate_model": candidate["model"],
                "candidate_prompt": candidate["prompt_version"],
                "active_release": pointer["active"],
                "gate_status": gate_status.get("decision", gate_status.get("status")),
            }
        ],
    }


def gate_allows_promotion() -> bool:
    gate = _read_json(GATE_FILE, None) or {}
    return gate.get("decision") == "promote"


def write_gate_status(decision: dict) -> None:
    GATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    GATE_FILE.write_text(json.dumps(decision, indent=2) + "\n")


def apply_gate_decision(decision: dict) -> dict:
    write_gate_status(decision)
    if decision.get("decision") != "promote":
        return {
            "applied": False,
            "pointer": get_pointer(),
            "decision": decision,
            "audit_event": "gate_held",
        }

    promoted = promote_release(decision["candidate_release"])
    return {
        "applied": True,
        "pointer": promoted,
        "decision": decision,
        "audit_event": "gate_promoted",
    }


async def run_release_gate(
    eval_set_id: str = "support-v1",
    thresholds: dict | None = None,
    client=None,
) -> dict:
    baseline = await evaluate_release("baseline", eval_set_id, client=client)
    candidate = await evaluate_release("candidate", eval_set_id, client=client)
    decision = evaluate_gate(
        baseline, candidate, thresholds or DEFAULT_THRESHOLDS
    )
    write_gate_status(decision)
    canary = select_canary("u-101")
    return {
        "baseline": baseline,
        "candidate": candidate,
        "decision": decision,
        "canary": canary,
        "events": [
            {
                "kind": "eval_report",
                "release": "baseline",
                "passed": baseline["passed"],
                "total": baseline["total"],
                "request_ids": baseline["request_ids"],
            },
            {
                "kind": "eval_report",
                "release": "candidate",
                "passed": candidate["passed"],
                "total": candidate["total"],
                "request_ids": candidate["request_ids"],
            },
            {
                "kind": "gate_decision",
                "decision": decision["decision"],
                "reasons": decision["reasons"],
            },
            {
                "kind": "canary",
                "assignment": canary["assignment"],
                "bucket": canary["bucket"],
                "label": canary["label"],
            },
        ],
    }
