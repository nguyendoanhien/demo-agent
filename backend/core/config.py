import json
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
CONFIG_DIR = PROJECT_ROOT / "config"
PROMPTS_DIR = PROJECT_ROOT / "prompts"

RELEASES = ("baseline", "candidate")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PROMPT_VERSION_PATTERN = re.compile(r"^[a-z0-9_]+$")


class ConfigError(ValueError):
    pass


class UnknownReleaseError(ConfigError):
    pass


@dataclass(frozen=True)
class ReleaseConfig:
    name: str
    model: str
    prompt_version: str
    max_tokens: int
    effort: str


def load_release(name: str) -> ReleaseConfig:
    if name not in RELEASES:
        raise UnknownReleaseError(f"Unknown release: {name!r}")

    payload = json.loads((CONFIG_DIR / f"{name}.json").read_text())

    model = payload.get("model")
    prompt_version = payload.get("prompt_version")
    max_tokens = payload.get("max_tokens")
    effort = payload.get("effort")

    if not isinstance(model, str) or not model:
        raise ConfigError(f"Release {name!r} has no pinned model ID")
    if not isinstance(prompt_version, str) or not PROMPT_VERSION_PATTERN.match(
        prompt_version
    ):
        raise ConfigError(f"Release {name!r} has an invalid prompt version")
    if not isinstance(max_tokens, int) or max_tokens <= 0:
        raise ConfigError(f"Release {name!r} has an invalid max_tokens")
    if effort not in EFFORTS:
        raise ConfigError(f"Release {name!r} has an unsupported effort {effort!r}")

    return ReleaseConfig(
        name=name,
        model=model,
        prompt_version=prompt_version,
        max_tokens=max_tokens,
        effort=effort,
    )


def load_prompt(prompt_version: str) -> str:
    root = PROMPTS_DIR.resolve()
    path = (root / f"{prompt_version}.md").resolve()

    if not path.is_relative_to(root) or not path.is_file():
        raise ConfigError(f"Unknown prompt version: {prompt_version!r}")

    return path.read_text()


def load_api_settings() -> dict:
    path = CONFIG_DIR / "claude_api.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def load_cli_settings() -> dict:
    path = CONFIG_DIR / "claude_code.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def load_pricing(file_name: str = "pricing.json") -> dict | None:
    path = CONFIG_DIR / file_name
    if not path.is_file():
        return None
    return json.loads(path.read_text())
