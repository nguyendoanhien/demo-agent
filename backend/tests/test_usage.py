from types import SimpleNamespace

import pytest

from core.usage import UsageRecord


def make_response(
    input_tokens: int = 10,
    cache_creation: int = 20,
    cache_read: int = 30,
    output_tokens: int = 40,
) -> SimpleNamespace:
    return SimpleNamespace(
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            cache_creation_input_tokens=cache_creation,
            cache_read_input_tokens=cache_read,
            output_tokens=output_tokens,
        ),
        _request_id="req_test_123",
    )


def test_total_input_includes_both_cache_fields():
    record = UsageRecord.from_response(make_response(), "claude-opus-5-5", 12.5)

    assert record.total_input_tokens == 60
    assert record.request_id == "req_test_123"
    assert record.elapsed_ms == 12.5


def test_missing_pricing_returns_none_with_reason():
    record = UsageRecord.from_response(make_response(), "claude-opus-5-5", 1.0)

    cost, reason = record.cost_usd(None)

    assert cost is None
    assert "pricing" in reason.lower()


def test_missing_model_rate_returns_none_with_reason():
    record = UsageRecord.from_response(make_response(), "claude-opus-5-5", 1.0)

    cost, reason = record.cost_usd({"models": {}})

    assert cost is None
    assert "claude-opus-5-5" in reason


def test_cost_covers_uncached_cache_write_cache_read_and_output():
    record = UsageRecord(
        model="claude-opus-5-5",
        elapsed_ms=1.0,
        input_tokens=1_000_000,
        cache_creation_input_tokens=1_000_000,
        cache_read_input_tokens=1_000_000,
        output_tokens=1_000_000,
    )
    pricing = {
        "models": {
            "claude-opus-5-5": {
                "input": 4.0,
                "output": 20.0,
                "cache_read": 0.4,
                "cache_write": 5.0,
            }
        }
    }

    cost, reason = record.cost_usd(pricing)

    assert cost == pytest.approx(29.4)
    assert reason == ""


def test_zero_usage_costs_zero():
    record = UsageRecord(
        model="claude-opus-5-5",
        elapsed_ms=0.0,
        input_tokens=0,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
        output_tokens=0,
    )
    pricing = {
        "models": {
            "claude-opus-5-5": {
                "input": 4.0,
                "output": 20.0,
                "cache_read": 0.4,
                "cache_write": 5.0,
            }
        }
    }

    cost, _ = record.cost_usd(pricing)

    assert cost == 0.0
