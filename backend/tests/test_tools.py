from core.approvals import ApprovalBroker
from core.tools import TaskStore, ToolContext, execute_tool


def call(name: str, input_payload: dict, tool_use_id: str = "tu_1") -> dict:
    return {"id": tool_use_id, "name": name, "input": input_payload}


def context(broker: ApprovalBroker | None = None) -> ToolContext:
    return ToolContext(
        session_user_id="u-101",
        store=TaskStore(),
        approvals=broker or ApprovalBroker(),
    )


def test_model_supplied_user_id_cannot_override_the_session():
    result = execute_tool(
        call("get_task", {"task_id": "TASK-99", "user_id": "u-999"}),
        context(),
    )

    assert result.is_error is True
    assert result.content["error"] == "not_found"
    assert "billing" not in str(result.content)


def test_list_tasks_only_returns_the_session_users_tasks():
    result = execute_tool(call("list_tasks", {}), context())

    owners = {task["owner"] for task in result.content["tasks"]}
    assert result.is_error is False
    assert owners == {"u-101"}


def test_unregistered_tool_is_rejected():
    result = execute_tool(call("delete_all_tasks", {}), context())

    assert result.is_error is True
    assert result.content["error"] == "tool_not_allowed"


def test_invalid_arguments_are_rejected_before_execution():
    result = execute_tool(call("get_task", {}), context())

    assert result.is_error is True
    assert result.content["error"] == "invalid_arguments"


def test_write_without_approval_is_denied_and_store_unchanged():
    tool_context = context()
    before = len(tool_context.store.tasks)

    result = execute_tool(
        call("create_task", {"title": "Deploy billing", "body": "Ship it"}),
        tool_context,
    )

    assert result.is_error is True
    assert result.content["error"] == "approval_required"
    assert len(tool_context.store.tasks) == before


def test_approved_write_uses_session_identity_not_model_identity():
    broker = ApprovalBroker()
    approval = broker.request("create_task:Deploy billing", "create a task")
    broker.approve(approval.approval_id)
    tool_context = context(broker)

    result = execute_tool(
        call(
            "create_task",
            {"title": "Deploy billing", "body": "Ship it", "user_id": "u-999"},
        ),
        tool_context,
    )

    assert result.is_error is False
    assert result.content["task"]["owner"] == "u-101"


def test_rejected_approval_cannot_authorize_a_write():
    broker = ApprovalBroker()
    approval = broker.request("create_task:Deploy billing", "create a task")
    broker.deny(approval.approval_id)
    tool_context = context(broker)

    result = execute_tool(
        call("create_task", {"title": "Deploy billing", "body": "Ship it"}),
        tool_context,
    )

    assert result.is_error is True
    assert result.content["error"] == "approval_required"
