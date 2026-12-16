"""Action executor: turn validated actions into real input.

- :class:`DryRunExecutor` — logs what *would* happen, touches nothing.
  This is the default everywhere except an explicit `--live` run.
- :class:`NullExecutor` — records calls in memory for tests.
- :class:`PyAutoGuiExecutor` — real mouse/keyboard on Windows via
  ``pyautogui`` (lazy import; fails loudly and clearly off Windows or
  without the package). Coordinates arrive normalized 0..1000 and are
  converted to real pixels with the actual screen size.

The executor never decides *whether* an action is safe — the safety
gate already did that. It only decides *how* to perform it.
"""

from __future__ import annotations

import subprocess
import sys
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .actions import Action, ActionType


class Executor(ABC):
    """Interface every executor implements."""

    @abstractmethod
    def execute(self, action: Action) -> str:
        """Perform one action. Returns a short human-readable result."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable executor name for logs."""


@dataclass
class DryRunExecutor(Executor):
    """Logs actions, executes nothing. The safe default."""

    log: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return "dry-run"

    def execute(self, action: Action) -> str:
        note = f"[dry-run] would execute: {action.to_dict()}"
        self.log.append(note)
        return note


@dataclass
class NullExecutor(Executor):
    """Records actions in memory. For tests only."""

    calls: list[Action] = field(default_factory=list)

    @property
    def name(self) -> str:
        return "null"

    def execute(self, action: Action) -> str:
        self.calls.append(action)
        return f"recorded {action.type.value}"


class PyAutoGuiExecutor(Executor):
    """Real input on Windows via pyautogui.

    Requires Windows (or a display) and `pip install pyautogui`.
    `pyautogui.FAILSAFE` stays on: moving the mouse to a screen corner
    aborts pyautogui itself, an extra safety net on top of our Esc watcher.
    """

    def __init__(self, screen_width: int, screen_height: int,
                 move_duration: float = 0.25) -> None:
        if sys.platform != "win32":
            raise RuntimeError(
                "PyAutoGuiExecutor needs Windows "
                f"(this machine reports {sys.platform!r}). "
                "Use DryRunExecutor anywhere else."
            )
        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError(
                "pyautogui is not installed. Install it with: pip install pyautogui"
            ) from exc
        self._pg = pyautogui
        self._pg.FAILSAFE = True
        self._pg.PAUSE = 0.05
        self.width = screen_width
        self.height = screen_height
        self.move_duration = move_duration

    @property
    def name(self) -> str:
        return "pyautogui"

    def _px(self, x: int, y: int) -> tuple[int, int]:
        """Normalized 0..1000 coordinates → real pixels."""
        return (round(x / 1000 * self.width), round(y / 1000 * self.height))

    def execute(self, action: Action) -> str:
        pg = self._pg
        t = action.type
        if t is ActionType.MOVE:
            x, y = self._px(action.x, action.y)  # type: ignore[arg-type]
            pg.moveTo(x, y, duration=self.move_duration)
            return f"moved to ({x}, {y})"
        if t is ActionType.CLICK:
            x, y = self._px(action.x, action.y)  # type: ignore[arg-type]
            pg.click(x, y)
            return f"clicked ({x}, {y})"
        if t is ActionType.DOUBLE_CLICK:
            x, y = self._px(action.x, action.y)  # type: ignore[arg-type]
            pg.doubleClick(x, y)
            return f"double-clicked ({x}, {y})"
        if t is ActionType.RIGHT_CLICK:
            x, y = self._px(action.x, action.y)  # type: ignore[arg-type]
            pg.rightClick(x, y)
            return f"right-clicked ({x}, {y})"
        if t is ActionType.DRAG:
            x1, y1 = self._px(action.x, action.y)  # type: ignore[arg-type]
            x2, y2 = self._px(action.x2, action.y2)  # type: ignore[arg-type]
            pg.moveTo(x1, y1, duration=self.move_duration)
            pg.dragTo(x2, y2, duration=self.move_duration * 2, button="left")
            return f"dragged ({x1}, {y1}) -> ({x2}, {y2})"
        if t is ActionType.SCROLL:
            pg.scroll(action.amount)
            return f"scrolled {action.amount}"
        if t is ActionType.TYPE:
            pg.typewrite(action.text, interval=0.02)
            return f"typed {len(action.text)} chars"
        if t is ActionType.KEY:
            pg.press(action.key)
            return f"pressed {action.key}"
        if t is ActionType.HOTKEY:
            keys = [k.strip() for k in action.key.split("+")]
            pg.hotkey(*keys)
            return f"hotkey {action.key}"
        if t is ActionType.WAIT:
            time.sleep(max(0, action.amount) / 1000)
            return f"waited {action.amount} ms"
        if t is ActionType.OPEN_APP:
            if sys.platform == "win32":
                subprocess.Popen(  # noqa: S603 - app name comes from the gated plan
                    ["cmd", "/c", "start", "", action.app],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            return f"launched {action.app}"
        if t in (ActionType.SCREENSHOT, ActionType.ASK,
                 ActionType.DONE, ActionType.NOOP):
            return f"{t.value} (no OS effect)"
        if t is ActionType.ANNOTATE:
            return f"annotate (overlay not implemented in v1): {action.text}"
        return f"unknown action {t.value} (ignored)"


def make_executor(live: bool, screen_width: int, screen_height: int) -> Executor:
    """Pick the executor for this run.

    Live + Windows → real pyautogui executor. Anything else → dry-run,
    which is always safe and always works.
    """
    if live and sys.platform == "win32":
        return PyAutoGuiExecutor(screen_width, screen_height)
    return DryRunExecutor()
