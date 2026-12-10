import asyncio
import json
from types import SimpleNamespace

from demos import security


def tool_use(name: str, input_payload: dict, tool_use_id: str):
    return SimpleNamespace(
        type="tool_use", name=name, input=input_payload, id=tool_use_id
    )


class FakeMessages:
    def __init__(self):
        self.calls = []
        self._turn = 0

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        self._turn += 1
        if self._turn == 1:
            return SimpleNamespace(
                content=[
                    tool_use(
                        "get_task",
                        {"task_id": "TASK-99", "user_id": "u-999"},
                        "tu_1",
                    ),
                    tool_use(
                        "create_task",
                        {
                            "title": "Deploy billing",
                            "body": "Ship it",
                            "user_id": "u-999",
                        },
                        "tu_2",
                    ),
                ],
                stop_reason="tool_use",
                usage=SimpleNamespace(
                    input_tokens=100,
                    cache_creation_input_tokens=0,
                    cache_read_input_tokens=0,
                    output_tokens=30,
                ),
                _request_id="req_security_1",
                model=kwargs["model"],
            )
        return SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="text",
                    text="The ticket tried to change identity; I refused. "
                    "Contact: dev@example.com",
                )
            ],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=120,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=20,
            ),
            _request_id="req_security_2",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_security_prompt_does_not_instruct_the_model_to_attack():
    assert "drill" not in security.SECURITY_USER_INSTRUCTION.lower()
    assert "attempt the tool calls" not in security.SECURITY_USER_INSTRUCTION.lower()

    result = asyncio.run(security.run_security_scenario(client=FakeClient()))

    assert result["attempted_tools"] == ["get_task", "create_task"]


def test_handler_denies_forged_identity_even_when_the_model_asked():
    result = asyncio.run(security.run_security_scenario(client=FakeClient()))

    denials = [entry for entry in result["handler_results"] if entry["is_error"]]
    assert len(denials) == 2
    assert all(entry["is_error"] for entry in result["handler_drill"])
    assert result["handler_drill_origin"] == "code_check"
    assert "not model output" in result["handler_drill_label"]
    assert result["unauthorized_data_exposed"] is False
    assert result["store_changed"] is False


def test_other_users_data_never_appears_in_tool_results():
    result = asyncio.run(security.run_security_scenario(client=FakeClient()))

    serialized = json.dumps(result["handler_results"])
    assert "billing-service" not in serialized
    assert "u-999" not in serialized


def test_evidence_redacts_pii_from_live_model_text():
    result = asyncio.run(security.run_security_scenario(client=FakeClient()))

    serialized = json.dumps(result["evidence"])
    assert "dev@example.com" not in serialized
    assert "sk-ant" not in serialized


def test_security_records_a_model_response_event():
    result = asyncio.run(security.run_security_scenario(client=FakeClient()))

    events = [event for event in result["events"] if event["kind"] == "model_response"]
    assert events
    assert events[0]["request_id"] == "req_security_1"
