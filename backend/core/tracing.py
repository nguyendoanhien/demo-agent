import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from core.redaction import redact_obj

EVIDENCE_ORIGINS = ("claude_api", "claude_code", "code_check")

RUN_STATES = (
    "idle",
    "running",
    "awaiting_approval",
    "succeeded",
    "incomplete",
    "blocked",
    "failed",
)

ALLOWED_TRANSITIONS = {
    "idle": {"running"},
    "running": {"awaiting_approval", "succeeded", "incomplete", "blocked", "failed"},
    "awaiting_approval": {"running", "blocked", "failed"},
    "succeeded": set(),
    "incomplete": set(),
    "blocked": set(),
    "failed": set(),
}


class RunStateError(ValueError):
    pass


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_run_evidence(
    scenario_id: str, prompt_version: str, model: str
) -> "RunEvidence":
    return RunEvidence(
        run_id=f"run-{uuid.uuid4().hex[:12]}",
        scenario_id=scenario_id,
        started_at=utc_now_iso(),
        prompt_version=prompt_version,
        model=model,
    )


@dataclass
class RunEvidence:
    run_id: str
    scenario_id: str
    started_at: str
    prompt_version: str
    model: str
    events: list[dict] = field(default_factory=list)
    responses: list[dict] = field(default_factory=list)
    usage: list[dict] = field(default_factory=list)
    outcome: str = "running"

    def add_event(self, kind: str, **details: object) -> None:
        self.events.append({"kind": kind, **details})

    def record_response(
        self,
        *,
        origin: str,
        request_id: str,
        measured_at: str,
        model_response: object = None,
        usage: dict | None = None,
        eval_score: float | None = None,
    ) -> None:
        if origin not in EVIDENCE_ORIGINS:
            raise ValueError(f"Unknown evidence origin: {origin!r}")
        if not request_id:
            raise ValueError("A live response record needs a real request id")

        record: dict[str, object] = {
            "origin": origin,
            "request_id": request_id,
            "measured_at": measured_at,
            "model_response": model_response,
        }
        if eval_score is not None:
            record["eval_score"] = eval_score
        self.responses.append(record)

        if usage is not None:
            self.usage.append({**usage, "request_id": request_id})

    def to_dict(self) -> dict:
        return redact_obj(asdict(self))


@dataclass
class AppRun:
    run_id: str
    scenario_id: str
    release: str
    evidence: RunEvidence
    state: str = "idle"
    error: str | None = None
    origin: str | None = None
    result: dict | None = None

    def transition(self, target: str) -> None:
        if target not in RUN_STATES:
            raise RunStateError(f"Unknown run state: {target!r}")
        if target not in ALLOWED_TRANSITIONS[self.state]:
            raise RunStateError(f"Cannot move from {self.state!r} to {target!r}")
        self.state = target

    def record_response(
        self,
        *,
        origin: str,
        request_id: str,
        measured_at: str,
        model_response: object = None,
        usage: dict | None = None,
        eval_score: float | None = None,
    ) -> None:
        self.evidence.record_response(
            origin=origin,
            request_id=request_id,
            measured_at=measured_at,
            model_response=model_response,
            usage=usage,
            eval_score=eval_score,
        )
        if self.state == "idle":
            self.transition("running")

    def deny_approval(self, reason: str) -> None:
        self.error = f"Approval rejected: {reason}"
        self.transition("blocked")

    def public(self) -> dict:
        live = [
            record
            for record in self.evidence.responses
            if record.get("origin") in EVIDENCE_ORIGINS and record.get("request_id")
        ]
        usage = [
            record for record in self.evidence.usage if record.get("request_id")
        ]
        costs = [record.get("cost_usd") for record in usage]
        cost_total = (
            sum(cost for cost in costs if cost is not None)
            if costs and all(cost is not None for cost in costs)
            else None
        )
        eval_scores = [
            record["eval_score"]
            for record in live
            if record.get("eval_score") is not None
        ]

        view = {
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
            "release": self.release,
            "started_at": self.evidence.started_at,
            "state": self.state,
            "evidence_origin": (
                live[0]["origin"]
                if live
                else (self.origin if self.result is not None else None)
            ),
            "measured_at": live[-1]["measured_at"] if live else None,
            "request_ids": [record["request_id"] for record in live],
            "model_response": live[-1].get("model_response") if live else None,
            "usage": usage,
            "cost_usd": cost_total,
            "eval_score": eval_scores[-1] if eval_scores else None,
            "trace": self.evidence.events,
            "error": self.error,
            "result": redact_obj(self.result) if self.result is not None else None,
        }
        return redact_obj(view)
