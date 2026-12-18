"""Config, state and API-key loading. All paths come from the environment or XDG defaults."""

from __future__ import annotations

import getpass
import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    """A user-facing problem with config, state or credentials."""


def config_path() -> Path:
    if env := os.environ.get("CLOCKTOWER_CONFIG"):
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "clocktower" / "config.toml"


def state_dir() -> Path:
    if env := os.environ.get("CLOCKTOWER_STATE_DIR"):
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "clocktower"


@dataclass
class Config:
    workspace_id: str = ""
    user_id: str = ""
    timezone: str = ""
    week_start: str = "monday"
    stale_hours: float = 4.0
    keyring_service: str = "clocktower"
    keyring_user: str = ""
    days_off: list[str] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = path or config_path()
        if not path.exists():
            raise ConfigError(f"no config at {path}; run `clocktower init`")
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: Path | None = None) -> Path:
        path = path or config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f'workspace_id = "{self.workspace_id}"',
            f'user_id = "{self.user_id}"',
            f'timezone = "{self.timezone}"',
            f'week_start = "{self.week_start}"',
            f"stale_hours = {self.stale_hours}",
            f'keyring_service = "{self.keyring_service}"',
            f'keyring_user = "{self.keyring_user}"',
            "days_off = [" + ", ".join(f'"{d}"' for d in self.days_off) + "]",
            "",
            "[aliases]",
            *(f'"{k}" = "{v}"' for k, v in sorted(self.aliases.items())),
            "",
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
        return path


def api_key(cfg: Config) -> str:
    if key := os.environ.get("CLOCKIFY_API_KEY"):
        return key
    try:
        import keyring
    except ImportError as exc:  # pragma: no cover - keyring is a dependency
        raise ConfigError("set CLOCKIFY_API_KEY or install keyring") from exc
    user = cfg.keyring_user or getpass.getuser()
    key = keyring.get_password(cfg.keyring_service, user)
    if not key:
        raise ConfigError(
            f"no API key: set CLOCKIFY_API_KEY or store one in the keychain "
            f"(service '{cfg.keyring_service}', account '{user}')"
        )
    return key


class JsonState:
    """A small JSON file in the state directory."""

    def __init__(self, name: str, default):
        self.path = state_dir() / name
        self.default = default

    def read(self):
        if not self.path.exists():
            return json.loads(json.dumps(self.default))
        return json.loads(self.path.read_text(encoding="utf-8"))

    def write(self, value) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
        tmp.replace(self.path)


def running_state() -> JsonState:
    return JsonState("running.json", {})


def history_state() -> JsonState:
    return JsonState("history.json", {})
