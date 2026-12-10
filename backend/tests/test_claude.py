from pathlib import Path

import anthropic
import httpx2
import pytest

from core import claude

MESSAGES_URL = "https://api.anthropic.com/v1/messages"


def make_status_error(error_class, status_code: int, message: str = "error"):
    request = httpx2.Request("POST", MESSAGES_URL)
    response = httpx2.Response(status_code, request=request)
    return error_class(message, response=response, body={"error": message})


def test_classifies_typed_api_errors():
    assert (
        claude.classify_api_error(make_status_error(anthropic.AuthenticationError, 401))
        == "authentication"
    )
    assert (
        claude.classify_api_error(make_status_error(anthropic.PermissionDeniedError, 403))
        == "permission"
    )
    assert (
        claude.classify_api_error(make_status_error(anthropic.NotFoundError, 404))
        == "not_found"
    )
    assert (
        claude.classify_api_error(make_status_error(anthropic.RateLimitError, 429))
        == "rate_limit"
    )
    assert (
        claude.classify_api_error(make_status_error(anthropic.BadRequestError, 400))
        == "bad_request"
    )
    assert (
        claude.classify_api_error(make_status_error(anthropic.APIStatusError, 500))
        == "server"
    )


def test_timeout_is_not_reported_as_a_generic_connection_error():
    request = httpx2.Request("POST", MESSAGES_URL)

    assert claude.classify_api_error(anthropic.APITimeoutError(request=request)) == "timeout"
    assert claude.classify_api_error(anthropic.APIConnectionError(request=request)) == "connection"


def test_missing_credentials_raise_a_typed_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.setattr(claude, "profile_directory", lambda: Path("/nonexistent/team2-profile"))

    with pytest.raises(claude.MissingCredentialsError):
        claude.new_client()


def test_client_construction_keeps_sdk_retry_ownership(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")
    monkeypatch.setattr(claude, "profile_directory", lambda: Path("/nonexistent/team2-profile"))

    client = claude.new_client()

    assert client.max_retries == claude.MAX_RETRIES


def test_request_id_is_captured_from_response():
    class Response:
        _request_id = "req_test_456"

    assert claude.request_id_of(Response()) == "req_test_456"
    assert claude.request_id_of(object()) is None
