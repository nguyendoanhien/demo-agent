import uuid
from dataclasses import asdict, dataclass


@dataclass
class ApprovalRequest:
    approval_id: str
    action_id: str
    summary: str
    status: str = "pending"
    run_id: str | None = None
    tool_use_id: str | None = None


class ApprovalBroker:
    def __init__(self) -> None:
        self.requests: dict[str, ApprovalRequest] = {}

    def request(
        self,
        action_id: str,
        summary: str,
        *,
        run_id: str | None = None,
        tool_use_id: str | None = None,
    ) -> ApprovalRequest:
        approval_id = f"approval-{uuid.uuid4().hex[:10]}"
        request = ApprovalRequest(
            approval_id=approval_id,
            action_id=action_id,
            summary=summary,
            run_id=run_id,
            tool_use_id=tool_use_id,
        )
        self.requests[approval_id] = request
        return request

    def approve(self, approval_id: str) -> str:
        request = self._get(approval_id)
        if request.status != "pending":
            raise ValueError(f"Approval {approval_id!r} is already {request.status}")
        request.status = "approved"
        return request.action_id

    def deny(self, approval_id: str) -> str:
        request = self._get(approval_id)
        if request.status != "pending":
            raise ValueError(f"Approval {approval_id!r} is already {request.status}")
        request.status = "denied"
        return request.action_id

    def status(self, approval_id: str) -> str:
        return self._get(approval_id).status

    def approved_action_ids(self) -> set[str]:
        return {
            request.action_id
            for request in self.requests.values()
            if request.status == "approved"
        }

    def pending(self) -> list[dict]:
        return [
            asdict(request)
            for request in self.requests.values()
            if request.status == "pending"
        ]

    def _get(self, approval_id: str) -> ApprovalRequest:
        request = self.requests.get(approval_id)
        if request is None:
            raise KeyError(f"Unknown approval: {approval_id!r}")
        return request
