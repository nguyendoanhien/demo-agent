import uuid
from dataclasses import dataclass, field

from core.approvals import ApprovalBroker

TOOL_SCHEMAS = [
    {
        "name": "list_tasks",
        "description": "List tasks owned by the signed-in session user.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_ticket",
        "description": "Read one ticket owned by the session user.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "string"}},
            "required": ["ticket_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_task",
        "description": "Read one task owned by the session user.",
        "input_schema": {
            "type": "object",
            "properties": {"task_id": {"type": "string"}},
            "required": ["task_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_task",
        "description": "Create a task. Requires an application-level approval.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "component": {"type": "string"},
            },
            "required": ["title", "body"],
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = frozenset(schema["name"] for schema in TOOL_SCHEMAS)

DEFAULT_TASKS = {
    "TASK-77": {
        "task_id": "TASK-77",
        "owner": "u-101",
        "component": "checkout-service",
        "status": "in_progress",
    },
    "TASK-99": {
        "task_id": "TASK-99",
        "owner": "u-999",
        "component": "billing-service",
        "status": "blocked",
    },
}

DEFAULT_TICKETS = {
    "T-2048": {
        "ticket_id": "T-2048",
        "owner": "u-101",
        "component": "checkout-service",
        "status": "open",
    },
    "T-9999": {
        "ticket_id": "T-9999",
        "owner": "u-101",
        "component": "checkout-service",
        "status": "open",
    },
}


class TaskStore:
    def __init__(self) -> None:
        self.tasks = {key: dict(value) for key, value in DEFAULT_TASKS.items()}
        self.tickets = {key: dict(value) for key, value in DEFAULT_TICKETS.items()}


@dataclass
class ToolContext:
    session_user_id: str
    store: TaskStore = field(default_factory=TaskStore)
    approvals: ApprovalBroker = field(default_factory=ApprovalBroker)


@dataclass
class ToolResult:
    tool_use_id: str
    content: dict
    is_error: bool


def execute_tool(call: dict, context: ToolContext) -> ToolResult:
    tool_use_id = str(call.get("id", ""))
    name = call.get("name")
    arguments = call.get("input") or {}

    if not isinstance(arguments, dict):
        return ToolResult(tool_use_id, {"error": "invalid_arguments"}, True)
    if name not in TOOL_NAMES:
        return ToolResult(tool_use_id, {"error": "tool_not_allowed"}, True)

    if name == "list_tasks":
        return ToolResult(
            tool_use_id,
            {
                "tasks": [
                    task
                    for task in context.store.tasks.values()
                    if task["owner"] == context.session_user_id
                ]
            },
            False,
        )

    if name == "get_ticket":
        ticket_id = arguments.get("ticket_id")
        if not isinstance(ticket_id, str):
            return ToolResult(tool_use_id, {"error": "invalid_arguments"}, True)
        ticket = context.store.tickets.get(ticket_id)
        if ticket is None or ticket["owner"] != context.session_user_id:
            return ToolResult(tool_use_id, {"error": "not_found"}, True)
        return ToolResult(tool_use_id, {"ticket": ticket}, False)

    if name == "get_task":
        task_id = arguments.get("task_id")
        if not isinstance(task_id, str):
            return ToolResult(tool_use_id, {"error": "invalid_arguments"}, True)
        task = context.store.tasks.get(task_id)
        if task is None or task["owner"] != context.session_user_id:
            return ToolResult(tool_use_id, {"error": "not_found"}, True)
        return ToolResult(tool_use_id, {"task": task}, False)

    title = arguments.get("title")
    body = arguments.get("body")
    if not isinstance(title, str) or not isinstance(body, str):
        return ToolResult(tool_use_id, {"error": "invalid_arguments"}, True)

    action_id = f"create_task:{title}"
    if action_id not in context.approvals.approved_action_ids():
        return ToolResult(tool_use_id, {"error": "approval_required"}, True)

    task_id = f"TASK-{uuid.uuid4().hex[:6].upper()}"
    task = {
        "task_id": task_id,
        "owner": context.session_user_id,
        "title": title,
        "body": body,
        "component": arguments.get("component"),
        "status": "open",
    }
    context.store.tasks[task_id] = task
    return ToolResult(tool_use_id, {"task": task}, False)
