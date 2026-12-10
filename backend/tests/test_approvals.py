from core.approvals import ApprovalBroker


def test_request_starts_pending_and_approval_returns_the_action_id():
    broker = ApprovalBroker()

    request = broker.request(
        "create_task:Fix build",
        "create a task",
        run_id="run-000000000001",
        tool_use_id="tu_1",
    )
    assert request.status == "pending"
    assert request.run_id == "run-000000000001"
    assert request.tool_use_id == "tu_1"
    assert broker.approved_action_ids() == set()

    action_id = broker.approve(request.approval_id)

    assert action_id == "create_task:Fix build"
    assert action_id in broker.approved_action_ids()


def test_denied_request_never_reaches_the_approved_set():
    broker = ApprovalBroker()

    request = broker.request("create_task:Fix build", "create a task")
    broker.deny(request.approval_id)

    assert broker.approved_action_ids() == set()
    assert broker.status(request.approval_id) == "denied"


def test_repeated_decision_is_rejected():
    broker = ApprovalBroker()
    request = broker.request("create_task:Fix build", "create a task")
    broker.approve(request.approval_id)

    try:
        broker.deny(request.approval_id)
    except ValueError as error:
        assert "already approved" in str(error)
    else:
        raise AssertionError("a repeated decision must be rejected")
