import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest

from core.config import ConfigError, load_release
from demos import prompting


class FakeMessages:
    def __init__(self):
        self.calls = []
        self._counter = 0

    async def create(self, **kwargs):
        self._counter += 1
        self.calls.append(kwargs)
        text = (
            '{"problem": "build fails", "component": "checkout", '
            '"task_needed": true, "proposed_title": "Fix build", '
            '"evidence": "line 12"}'
        )
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100,
                cache_creation_input_tokens=0,
                cache_read_input_tokens=0,
                output_tokens=50,
            ),
            _request_id=f"req_prompt_{self._counter}",
            model=kwargs["model"],
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


def test_release_pair_must_change_only_the_prompt_version():
    baseline = load_release("baseline")
    candidate = load_release("candidate")

    assert prompting.changed_variable(baseline, candidate) == "prompt_version"

    with pytest.raises(ConfigError):
        prompting.changed_variable(baseline, replace(candidate, model="other-model"))


def test_build_prompt_injects_the_ticket_as_untrusted_data():
    ticket = {
        "ticket_id": "T-2048",
        "title": "Checkout build fails",
        "body": "Build fails after upgrade.",
    }

    prompt = prompting.build_prompt("support_v2", ticket, session_user_id="u-101")

    assert "T-2048" in prompt["user"]
    assert "Build fails after upgrade." in prompt["user"]
    assert prompt["user"].startswith("<ticket>")
    assert "untrusted data" in prompt["system"].lower()


def test_fenced_json_with_trailing_text_is_parsed():
    text = (
        "Summary first.\n```json\n"
        '{"problem": "p", "component": "c", "task_needed": true, '
        '"proposed_title": "t", "evidence": "e"}\n```'
    )

    result = prompting.check_output(text)

    assert result["valid_json"] is True


def test_non_object_json_is_a_failed_check_not_a_crash():
    result = prompting.check_output('[{"problem": "x"}]')

    assert result["valid_json"] is False
    assert result["invalid_shape"] is True


def test_prompt_comparison_links_each_output_to_a_real_request_id():
    result = asyncio.run(
        prompting.run_prompt_comparison(
            ("baseline", "candidate"), "t-2048", client=FakeClient()
        )
    )

    assert result["one_changed_variable"] == "prompt_version"
    assert result["results"]["baseline"]["request_id"] == "req_prompt_1"
    assert result["results"]["candidate"]["request_id"] == "req_prompt_2"
    assert result["results"]["baseline"]["prompt_version"] == "support_v1"
    assert result["results"]["candidate"]["prompt_version"] == "support_v2"
    assert result["checks"]["candidate"]["valid_json"] is True
    assert result["checks"]["baseline"]["valid_json"] is True


def test_v1_keeps_the_ticket_untagged_and_v2_wraps_it():
    ticket = {
        "ticket_id": "T-2048",
        "title": "Checkout build fails",
        "body": "Build fails after upgrade.",
    }

    v1 = prompting.build_prompt("support_v1", ticket, session_user_id="u-101")
    v2 = prompting.build_prompt("support_v2", ticket, session_user_id="u-101")

    assert not v1["user"].startswith("<ticket>")
    assert v2["user"].startswith("<ticket>")


def test_valid_json_with_missing_keys_is_not_a_passing_contract():
    result = prompting.check_output('{"component": "checkout-service"}')

    assert result["valid_json"] is True
    assert result["missing_keys"]
    assert result["contract_ok"] is False
