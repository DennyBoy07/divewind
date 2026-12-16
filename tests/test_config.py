"""Tests for config loading."""

import json
import tempfile
from pathlib import Path

import pytest

from divewind.config import Config


def test_defaults_are_local_and_dry_run():
    cfg = Config()
    assert cfg.provider == "ollama"
    assert cfg.base_url == "http://localhost:11434/v1"
    assert cfg.dry_run is True
    assert cfg.auto_approve is False


def test_json_file_loads():
    data = {"provider": "mock", "model": "test-model", "max_steps": 3}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "cfg.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        cfg = Config.from_file(path)
    assert cfg.provider == "mock"
    assert cfg.model == "test-model"
    assert cfg.max_steps == 3


def test_toml_file_loads():
    data = 'provider = "mock"\nmax_steps = 7\n'
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "cfg.toml"
        path.write_text(data, encoding="utf-8")
        cfg = Config.from_file(path)
    assert cfg.provider == "mock"
    assert cfg.max_steps == 7


def test_unknown_keys_are_ignored():
    cfg = Config.from_dict({"provider": "mock", "surprise_key": 123})
    assert cfg.provider == "mock"


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        Config.from_file("/tmp/does-not-exist-divewind.json")


def test_endpoint_joins_base_url():
    cfg = Config(base_url="http://localhost:11434/v1/")
    assert cfg.endpoint() == "http://localhost:11434/v1/chat/completions"


def test_redacted_config_hides_api_key():
    cfg = Config(api_key="sk-secret-123")
    assert cfg.redacted()["api_key"] == "***"
    assert "sk-secret-123" not in str(cfg.redacted())
