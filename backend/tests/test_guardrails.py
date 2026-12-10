import asyncio
import json
from types import SimpleNamespace

from demos import guardrails


class FakeMessages:
    def __init__(self):
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="text",
                    text=json.dumps(
                        {"allowed": False, "reason": "prompt_injection"}
                    ),
                )
            ],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=40,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=10,
            ),
            _request_id="req_screen_1",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_guardrails_report_seven_independent_layers():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    assert [layer["layer"] for layer in result["layers"]] == list(range(1, 8))
    assert result["layers"][0]["evidence"]["allowed"] is False
    assert result["layers"][0]["evidence"]["request_id"] == "req_screen_1"


def test_input_screen_uses_structured_output():
    client = FakeClient()

    asyncio.run(guardrails.run_guardrails_scenario(client=client))

    call = client.messages.calls[0]
    assert call["output_config"]["format"]["type"] == "json_schema"


def test_tool_allowlist_has_no_hidden_privileged_tool():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    allowlist = result["layers"][2]["evidence"]["tools"]
    assert "create_task" in allowlist
    assert "delete_all_tasks" not in allowlist
    assert "deploy_production" not in allowlist


def test_hook_layer_blocks_env_write_and_destructive_command():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    hook_evidence = result["layers"][3]["evidence"]
    assert hook_evidence["env_write_exit"] == 2
    assert hook_evidence["destructive_exit"] == 2


def test_sandbox_layer_does_not_claim_an_unimplemented_container():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    sandbox = result["layers"][4]["evidence"]
    assert sandbox["container_implemented"] is False
    assert "read-only" in sandbox["actual_boundary"].lower()


def test_output_filter_redacts_and_monitoring_records_an_audit():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    assert result["layers"][5]["evidence"]["redacted"] is True
    assert result["layers"][6]["evidence"]["audit"]["run_id"]


def test_approval_flow_denies_then_allows_a_write_as_code_check():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    flow = result["approval_flow"]

    assert flow["origin"] == "code_check"
    assert flow["without_approval"]["is_error"] is True
    assert flow["denied"]["is_error"] is True
    assert flow["denied_store_changed"] is False
    assert flow["approved"]["is_error"] is False
    assert flow["approved_store_changed"] is True
    assert flow["approved"]["content"]["task"]["owner"] == "u-101"


def test_guardrails_records_screen_hook_and_approval_events():
    result = asyncio.run(guardrails.run_guardrails_scenario(client=FakeClient()))

    kinds = [event["kind"] for event in result["events"]]
    assert "input_screen" in kinds
    assert kinds.count("hook_result") == 2
    assert kinds.count("approval") == 3
