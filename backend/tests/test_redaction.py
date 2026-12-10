from core.redaction import redact, redact_obj


def test_redacts_api_key_and_email():
    text = "key sk-ant-api03-abcdefghijklmnop email dev@example.com"

    cleaned = redact(text)

    assert "sk-ant" not in cleaned
    assert "dev@example.com" not in cleaned
    assert cleaned.count("[REDACTED]") >= 2


def test_redacts_bearer_tokens():
    cleaned = redact("Authorization: Bearer abcdefghijklmnop1234")

    assert "abcdefghijklmnop1234" not in cleaned


def test_redacts_nested_structures():
    payload = {
        "headers": {"authorization": "Bearer abcdefghijklmnop"},
        "nested": [{"contact": "a@b.co"}],
    }

    cleaned = redact_obj(payload)
    serialized = str(cleaned)

    assert "abcdefghijklmnop" not in serialized
    assert "a@b.co" not in serialized


def test_leaves_ordinary_text_alone():
    text = "Ticket T-2048 is blocked by an expired token."

    assert redact(text) == text
