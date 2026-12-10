import json

from core.config import PROJECT_ROOT
from core.evals import compare_candidates, route_task, store_measurement_report

CANDIDATES_FILE = PROJECT_ROOT / "config" / "routing_candidates.json"


def load_candidates() -> list[dict]:
    return json.loads(CANDIDATES_FILE.read_text())


async def run_routing_eval(eval_set_id: str = "support-v1", client=None) -> dict:
    candidates = load_candidates()
    report = await compare_candidates(eval_set_id, candidates, client=client)
    report_id = store_measurement_report(report)
    completed = sum(candidate["completed"] for candidate in report["candidates"])
    route = route_task(report_id)
    events = [
        {
            "kind": "candidate_measured",
            "model": candidate["model"],
            "effort": candidate["effort"],
            "passed": candidate["passed"],
            "total": candidate["total"],
            "cost_per_completed_task": candidate["cost_per_completed_task"],
            "elapsed_ms": candidate["elapsed_ms"],
        }
        for candidate in report["candidates"]
    ]
    events.append(
        {
            "kind": "route_selected",
            "selected": route["selected"],
            "reason": route["reason"],
        }
    )
    return {
        "report_id": report_id,
        "report": report,
        "route": route,
        "outcome": "succeeded" if completed else "failed",
        "events": events,
    }
