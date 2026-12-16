"""Configuration for Divewind.

Defaults are free and local-first: Ollama on localhost, no API key needed.
Config can come from a TOML/JSON file (divewind.toml / divewind.json),
environment variables (DIVEWIND_*), or CLI flags (which win).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODEL = "qwen2.5-vl:7b"  # small vision model that runs in Ollama
DEFAULT_BASE_URL = "http://localhost:11434/v1"


@dataclass
class Config:
    """All knobs for a Divewind run."""

    provider: str = "ollama"          # "ollama" | "openai_compatible" | "mock"
    base_url: str = DEFAULT_BASE_URL  # OpenAI-compatible base URL (…/v1)
    model: str = DEFAULT_MODEL
    api_key: str = ""                 # only for non-local endpoints; never logged
    fps: int = 2                      # screen frames per second sent to the planner
    max_steps: int = 25               # planner rounds per task
    dry_run: bool = True              # True = log only, never touch the OS
    auto_approve: bool = False        # False = ask before every "confirm" action
    frame_scale: float = 0.5          # downscale frames before sending to the model
    change_threshold: float = 0.01    # fraction of pixels that must change to resend a frame
    log_dir: str = "runs"
    stt: str = "text"                 # "text" | "whisper_local"
    stt_language: str = "en"
    custom_instructions: str = ""     # sent to the planner every turn
    streaming: bool = False           # execute DSL lines as they arrive
    screen_width: int = 1920          # used to convert 0..1000 coords; auto-detected on Windows
    screen_height: int = 1080

    @classmethod
    def from_file(cls, path: str | Path) -> "Config":
        """Load a config file (JSON, or TOML when tomllib is available)."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"config file not found: {path}")
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            data = json.loads(text)
        elif path.suffix.lower() == ".toml":
            try:
                import tomllib
            except ModuleNotFoundError as exc:  # Python < 3.11
                raise RuntimeError("TOML config needs Python 3.11+") from exc
            data = tomllib.loads(text)
        else:
            raise ValueError(f"unsupported config format: {path.suffix} (use .json or .toml)")
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        """Build a Config from a plain dict, ignoring unknown keys."""
        known = {f.name for f in cls.__dataclass_fields__.values()}
        clean = {k: v for k, v in data.items() if k in known}
        return cls(**clean)

    @classmethod
    def from_env(cls) -> "Config":
        """Build a Config from DIVEWIND_* environment variables."""
        cfg = cls()
        if v := os.environ.get("DIVEWIND_PROVIDER"):
            cfg.provider = v
        if v := os.environ.get("DIVEWIND_BASE_URL"):
            cfg.base_url = v
        if v := os.environ.get("DIVEWIND_MODEL"):
            cfg.model = v
        if v := os.environ.get("DIVEWIND_API_KEY"):
            cfg.api_key = v
        if v := os.environ.get("DIVEWIND_MAX_STEPS"):
            cfg.max_steps = int(v)
        if v := os.environ.get("DIVEWIND_LIVE"):
            cfg.dry_run = v.strip().lower() not in ("1", "true", "yes")
        return cfg

    def merge_cli(self, **overrides) -> "Config":
        """Return a copy with CLI-provided overrides applied (None = keep)."""
        import dataclasses

        changes = {k: v for k, v in overrides.items() if v is not None}
        return dataclasses.replace(self, **changes)

    def endpoint(self) -> str:
        """Full chat-completions URL for the configured provider."""
        return self.base_url.rstrip("/") + "/chat/completions"

    def redacted(self) -> dict:
        """A safe dict for logging: never includes the API key."""
        import dataclasses

        data = dataclasses.asdict(self)
        data["api_key"] = "***" if self.api_key else ""
        return data


DEFAULT_CONFIG_TOML = """# Divewind configuration — copy to divewind.toml and edit.
# Everything here is optional; defaults are local-first and free.
provider = "ollama"                       # ollama | openai_compatible | mock
base_url = "http://localhost:11434/v1"    # any OpenAI-compatible endpoint
model = "qwen2.5-vl:7b"                   # vision model in Ollama; change to yours
# api_key = ""                            # only for hosted endpoints, never commit it
fps = 2
max_steps = 25
dry_run = true                            # true = log only; --live to actually act
auto_approve = false
stt = "text"                              # text | whisper_local
stt_language = "en"
"""
