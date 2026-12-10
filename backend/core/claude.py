import os
from pathlib import Path

import anthropic

from core.config import load_api_settings

DEFAULT_TIMEOUT_SECONDS = 180.0
MAX_RETRIES = 2


class MissingCredentialsError(RuntimeError):
    pass


def profile_directory() -> Path:
    return Path.home() / ".config" / "anthropic"


def credentials_configured() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    if os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    if os.environ.get("ANTHROPIC_PROFILE"):
        return True
    return profile_directory().exists()


def new_client() -> anthropic.AsyncAnthropic:
    if not credentials_configured():
        raise MissingCredentialsError(
            "No Claude credentials: set ANTHROPIC_API_KEY or run `ant auth login`."
        )
    settings = load_api_settings()
    options = {
        "timeout": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": MAX_RETRIES,
    }
    if settings.get("base_url"):
        options["base_url"] = settings["base_url"]
    return anthropic.AsyncAnthropic(**options)


def classify_api_error(error: Exception) -> str:
    if isinstance(error, anthropic.APITimeoutError):
        return "timeout"
    if isinstance(error, anthropic.APIConnectionError):
        return "connection"
    if isinstance(error, anthropic.AuthenticationError):
        return "authentication"
    if isinstance(error, anthropic.PermissionDeniedError):
        return "permission"
    if isinstance(error, anthropic.NotFoundError):
        return "not_found"
    if isinstance(error, anthropic.RateLimitError):
        return "rate_limit"
    if isinstance(error, anthropic.BadRequestError):
        return "bad_request"
    if isinstance(error, anthropic.APIStatusError):
        return "server" if error.status_code >= 500 else "api_status"
    return "unknown"


def request_id_of(response: object) -> str | None:
    value = getattr(response, "_request_id", None)
    return value if isinstance(value, str) else None
