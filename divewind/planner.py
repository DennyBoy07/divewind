"""Planners: turn an instruction + screen frames into actions.

The planner interface is one method: ``plan(instruction, frames)``.
v1 ships two implementations:

- :class:`MockPlanner` — deterministic, scripted, no network. Used by
  tests, the demo, and the doctor check.
- :class:`OpenAICompatiblePlanner` — a thin HTTP client (stdlib
  ``urllib`` only, no vendor SDK) for any OpenAI-compatible chat
  endpoint. Defaults to local Ollama, so the agent is free by default.

A future streaming planner (execute each action line as it arrives) can
implement the same interface with a generator; the session only ever
calls ``plan()``.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .actions import PLANNER_SYSTEM_PROMPT, Action, ActionType, parse_plan
from .capture import Frame


class Planner(ABC):
    """Interface every planner implements."""

    @abstractmethod
    def plan(self, instruction: str, frames: list[Frame]) -> list[Action]:
        """Return the next actions for the instruction given the frames."""

    def plan_stream(self, instruction: str, frames: list[Frame]):
        """Yield actions as they become available (streaming).

        Default: run :meth:`plan` and yield its actions one by one.
        A streaming planner overrides this to execute each action line
        the moment it arrives — the original's key latency trick.
        """
        yield from self.plan(instruction, frames)

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable planner name for logs."""


@dataclass
class MockPlanner(Planner):
    """Scripted planner for tests and demo. No model, no network.

    Rules (deliberately boring and predictable):
    - "open notepad" → open Notepad, wait, type a line, done.
    - "click" + a target word → one click at screen center, done.
    - anything else → noop, then done on the second call.
    """

    _calls: int = field(default=0, init=False)

    @property
    def name(self) -> str:
        return "mock"

    def plan(self, instruction: str, frames: list[Frame]) -> list[Action]:
        self._calls += 1
        text = instruction.lower()
        if "notepad" in text:
            if self._calls == 1:
                return [
                    Action(type=ActionType.OPEN_APP, app="notepad"),
                    Action(type=ActionType.WAIT, amount=800),
                ]
            if self._calls == 2:
                return [
                    Action(type=ActionType.TYPE, text="Hello from Divewind."),
                    Action(type=ActionType.DONE),
                ]
            return [Action(type=ActionType.DONE)]
        if "click" in text:
            return [
                Action(type=ActionType.CLICK, x=500, y=500),
                Action(type=ActionType.DONE),
            ]
        if self._calls >= 2:
            return [Action(type=ActionType.DONE)]
        return [Action(type=ActionType.NOOP)]


class OpenAICompatiblePlanner(Planner):
    """Chat-completions planner for Ollama / any OpenAI-compatible server.

    Sends the instruction plus the latest frame as a vision message and
    parses the model's reply as a JSON action list. Uses only the standard
    library, so there is no vendor SDK to install or keep updated.

    Streaming: :meth:`plan_stream` requests ``stream: true`` and parses
    the line-oriented command DSL incrementally, yielding each action the
    moment its line is complete — the original's key latency trick.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: int = 120,
        custom_instructions: str = "",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.custom_instructions = custom_instructions

    def _system_prompt(self, dsl: bool = False) -> str:
        from .dsl import DSL_SYSTEM_PROMPT

        base = DSL_SYSTEM_PROMPT if dsl else PLANNER_SYSTEM_PROMPT
        if self.custom_instructions.strip():
            base += ("\n\nUser's custom instructions:\n"
                     f"{self.custom_instructions.strip()}")
        return base

    @property
    def name(self) -> str:
        return f"openai-compatible:{self.model}"

    def endpoint(self) -> str:
        """Full chat-completions URL for the configured provider."""
        return self.base_url.rstrip("/") + "/chat/completions"

    def _post(self, payload: dict) -> dict:
        url = self.endpoint()
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(
                f"planner request failed ({exc.code}): {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"cannot reach planner at {url} ({exc.reason}). "
                "Is Ollama running? Try: ollama serve"
            ) from exc

    def plan(self, instruction: str, frames: list[Frame]) -> list[Action]:
        content: list[dict] = [{"type": "text", "text": instruction}]
        if frames:
            latest = frames[-1]
            b64 = base64.b64encode(latest.png).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                }
            )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._system_prompt(dsl=False)},
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
        }
        data = self._post(payload)
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"unexpected planner response: {data!r}"[:500]) from exc
        return parse_plan(text or "")

    def plan_stream(self, instruction: str, frames: list[Frame]):
        """Stream DSL actions line by line as the model writes them."""
        from .dsl import parse_command_line

        content: list[dict] = [{"type": "text", "text": instruction}]
        if frames:
            latest = frames[-1]
            b64 = base64.b64encode(latest.png).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                }
            )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._system_prompt(dsl=True)},
                {"role": "user", "content": content},
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
            "stream": True,
        }
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint(),
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(
                f"planner request failed ({exc.code}): {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"cannot reach planner at {self.endpoint()} ({exc.reason}). "
                "Is Ollama running? Try: ollama serve"
            ) from exc
        buffer = ""
        with resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0]["delta"].get("content", "")
                except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                    continue
                buffer += delta
                while "\n" in buffer:
                    complete, buffer = buffer.split("\n", 1)
                    if complete.strip():
                        yield parse_command_line(complete)
        if buffer.strip():
            yield parse_command_line(buffer)


def make_planner(provider: str, base_url: str, model: str, api_key: str = "",
                 custom_instructions: str = "") -> Planner:
    """Build a planner from config values. Unknown provider → clear error."""
    provider = provider.lower()
    if provider == "mock":
        return MockPlanner()
    if provider in ("ollama", "openai_compatible", "openai-compatible"):
        return OpenAICompatiblePlanner(base_url, model, api_key,
                                       custom_instructions=custom_instructions)
    raise ValueError(
        f"unknown planner provider: {provider!r} "
        "(use 'ollama', 'openai_compatible', or 'mock')"
    )
