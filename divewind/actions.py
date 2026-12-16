"""The action language: what the planner may ask the executor to do.

Coordinates are normalized to 0..1000 across the screen (x: left→right,
y: top→bottom), the way vision models find them easiest. The executor
converts them to real pixels using the actual screen size.

This is our own JSON action format. It covers the same core verbs as the
line-oriented command DSLs used by other computer-use agents
(move/click/type/scroll/hotkey/wait/...), in a shape that is easy to
validate before anything executes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum


class ActionType(str, Enum):
    MOVE = "move"
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    DRAG = "drag"
    SCROLL = "scroll"
    TYPE = "type"
    KEY = "key"
    HOTKEY = "hotkey"
    WAIT = "wait"
    OPEN_APP = "open_app"
    SCREENSHOT = "screenshot"
    ASK = "ask"        # ask the user a question, then stop and wait
    DONE = "done"      # task finished successfully
    NOOP = "noop"      # do nothing this round
    ANNOTATE = "annotate"  # draw on screen (v1: logged only, overlay later)


# Action types that need a screen position.
_POSITIONED = {
    ActionType.MOVE,
    ActionType.CLICK,
    ActionType.DOUBLE_CLICK,
    ActionType.RIGHT_CLICK,
    ActionType.DRAG,
}

# Action types that need free text.
_TEXTED = {ActionType.TYPE, ActionType.ASK, ActionType.ANNOTATE}


@dataclass(frozen=True)
class Action:
    """One validated action. Immutable so the safety gate can trust it."""

    type: ActionType
    x: int | None = None          # 0..1000, normalized
    y: int | None = None          # 0..1000, normalized
    x2: int | None = None         # drag end, 0..1000
    y2: int | None = None         # drag end, 0..1000
    text: str = ""                # for type / ask
    key: str = ""                 # for key / hotkey, e.g. "enter", "ctrl+l"
    amount: int = 0               # scroll pixels (negative = up) / wait ms
    app: str = ""                 # for open_app, e.g. "notepad"
    raw: dict = field(default_factory=dict, compare=False)

    def __post_init__(self):
        if self.type in _POSITIONED:
            if self.x is None or self.y is None:
                raise ValueError(f"{self.type.value} needs x and y")
            for name, value in (("x", self.x), ("y", self.y)):
                if not 0 <= value <= 1000:
                    raise ValueError(f"{name} must be 0..1000, got {value}")
            if self.type is ActionType.DRAG:
                if self.x2 is None or self.y2 is None:
                    raise ValueError("drag needs x2 and y2")
                for name, value in (("x2", self.x2), ("y2", self.y2)):
                    if not 0 <= value <= 1000:
                        raise ValueError(f"{name} must be 0..1000, got {value}")
        if self.type in _TEXTED and not self.text.strip():
            raise ValueError(f"{self.type.value} needs non-empty text")
        if self.type in (ActionType.KEY, ActionType.HOTKEY) and not self.key.strip():
            raise ValueError(f"{self.type.value} needs a key")
        if self.type is ActionType.OPEN_APP and not self.app.strip():
            raise ValueError("open_app needs an app name")

    def to_dict(self) -> dict:
        """Serialize back to the JSON shape the planner produces."""
        out: dict = {"type": self.type.value}
        for name in ("x", "y", "x2", "y2", "text", "key", "amount", "app"):
            value = getattr(self, name)
            if value not in (None, "", 0):
                out[name] = value
        return out


def parse_action(raw: dict) -> Action:
    """Validate one raw dict from the planner into an Action.

    Raises ValueError with a plain message on anything malformed — the
    session treats that as a planner error, never as an instruction to run.
    """
    if not isinstance(raw, dict):
        raise ValueError(f"action must be an object, got {type(raw).__name__}")
    try:
        atype = ActionType(str(raw.get("type", "")).strip().lower())
    except ValueError:
        raise ValueError(f"unknown action type: {raw.get('type')!r}") from None

    def _coord(name: str) -> int | None:
        value = raw.get(name)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a number, got {value!r}")
        return int(value)

    return Action(
        type=atype,
        x=_coord("x"),
        y=_coord("y"),
        x2=_coord("x2"),
        y2=_coord("y2"),
        text=str(raw.get("text", "") or ""),
        key=str(raw.get("key", "") or ""),
        amount=int(raw.get("amount", 0) or 0),
        app=str(raw.get("app", "") or ""),
        raw=raw,
    )


_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def parse_plan(text: str) -> list[Action]:
    """Parse planner output into a list of Actions.

    Accepts a bare JSON array, a JSON object with an "actions" key, or
    either wrapped in a ```json fenced block. Anything else is a
    ValueError — the session asks the planner again or stops.
    """
    if not text or not text.strip():
        raise ValueError("empty planner output")
    candidate = text.strip()
    match = _JSON_FENCE.search(candidate)
    if match:
        candidate = match.group(1).strip()
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"planner output is not valid JSON: {exc}") from exc
    if isinstance(data, dict):
        if "actions" not in data:
            raise ValueError("planner JSON object has no 'actions' key")
        data = data["actions"]
    if not isinstance(data, list):
        raise ValueError("planner output must be a JSON array of actions")
    if not data:
        return [Action(type=ActionType.NOOP)]
    return [parse_action(item) for item in data]


PLANNER_SYSTEM_PROMPT = """You are the planner of a Windows computer-use agent.
You see the current screen (one screenshot) and the user's instruction.
Reply with ONLY a JSON array of actions, no other text. Each action is an
object with a "type" and the fields it needs.

Action types (coordinates are 0..1000 across the whole screen):
- {"type": "move", "x": 500, "y": 400}
- {"type": "click", "x": 500, "y": 400}
- {"type": "double_click", "x": 500, "y": 400}
- {"type": "right_click", "x": 500, "y": 400}
- {"type": "drag", "x": 100, "y": 100, "x2": 400, "y2": 400}
- {"type": "scroll", "amount": -300}   (negative = up, positive = down)
- {"type": "type", "text": "hello"}
- {"type": "key", "key": "enter"}      (enter, tab, esc, backspace, ...)
- {"type": "hotkey", "key": "ctrl+l"}  (keys joined with +, e.g. ctrl+c)
- {"type": "wait", "amount": 1000}     (milliseconds)
- {"type": "open_app", "app": "notepad"}
- {"type": "screenshot"}
- {"type": "ask", "text": "Which file should I open?"}
- {"type": "done"}                     (task finished)
- {"type": "noop"}                     (wait for the next screen)

Rules:
- Return only actions you are confident about from the screenshot.
- Prefer few, precise actions over long guesses. At most 8 actions per reply.
- Never invent credentials, never open password managers, never send
  messages or delete files unless the user explicitly asked for it.
- If the task looks complete, reply [{"type": "done"}].
- If you cannot see what to do, reply [{"type": "screenshot"}].
"""
