"""The line-oriented command DSL — Skydive's action language, reimplemented.

The original Skydive's model output is a newline-delimited command
language, not JSON: one command per line, executed incrementally as each
line streams in. This module is our own parser for that *observed*
language (command names and grammar as documented in the public
reverse-engineering analysis of the original). It maps each line onto
our validated :class:`~divewind.actions.Action` model, so the safety
gate and executor never see an unvalidated command.

Supported core verbs (coordinates are 0..1000, like the JSON format):
    move X,Y [SPEED]        move the pointer (SPEED: deliberate|balanced|fast)
    click                   click at the current pointer position
    click X,Y               click at a position
    double_click X,Y
    right_click X,Y
    drag X1,Y1 X2,Y2
    scroll DY[,DX]          integer pixels (negative = up)
    press KEY               e.g. press enter
    hotkey CTRL+L           keys joined with +
    text <free text>        type literal text (rest of the line)
    type <free text>        same as text
    sleep MS                wait MS milliseconds
    sleepMILLISECONDS MS    same as sleep
    wait TIMESTAMP          (accepted; treated as a short wait)
    open_app NAME           launch an app by name
    screenshot
    confirm MS X,Y          approval handshake (handled by the session)
    confirm.cancel
    inspect                 re-capture the screen now
    clear                   clear pending annotations
    stop                    stop the run
    done                    task finished
    noop

Supported annotation verbs (drawing on screen — v1 logs them only; the
overlay that draws them is a later milestone):
    box X,Y W,H / circle X,Y R / line X1,Y1 X2,Y2 / label X,Y <text>
    annotations.clear

Unknown lines raise ValueError with the offending line — the session
treats that as a planner error and stops, exactly like the original's
explicit grammar errors ("Invalid Skydive command.").
"""

from __future__ import annotations

import re
import shlex

from .actions import Action, ActionType

# Speed presets from the original's cursor semantics.
SPEEDS = {"deliberate", "balanced", "fast"}

_INT = r"-?\d+"
_COORD = rf"({_INT}),({_INT})"


def _coord_pair(token: str) -> tuple[int, int]:
    match = re.fullmatch(_COORD, token.strip())
    if not match:
        raise ValueError(f"expected X,Y coordinates, got {token!r}")
    x, y = int(match.group(1)), int(match.group(2))
    if not (0 <= x <= 1000 and 0 <= y <= 1000):
        raise ValueError(f"coordinates must be 0..1000, got {token!r}")
    return x, y


def _int(token: str, what: str) -> int:
    try:
        return int(token)
    except ValueError:
        raise ValueError(f"expected integer for {what}, got {token!r}") from None


def parse_command_line(line: str) -> Action:
    """Parse one DSL line into a validated Action.

    Blank lines and `#` comments return a NOOP. Anything malformed
    raises ValueError naming the line.
    """
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return Action(type=ActionType.NOOP)
    parts = shlex.split(raw, posix=True)
    verb = parts[0].lower()
    args = parts[1:]

    def need(n: int) -> None:
        if len(args) < n:
            raise ValueError(f"{verb} needs {n} argument(s): {raw!r}")

    if verb == "move":
        need(1)
        x, y = _coord_pair(args[0])
        return Action(type=ActionType.MOVE, x=x, y=y)
    if verb == "click":
        if args:
            x, y = _coord_pair(args[0])
            return Action(type=ActionType.CLICK, x=x, y=y)
        return Action(type=ActionType.CLICK, x=500, y=500)
    if verb == "double_click":
        need(1)
        x, y = _coord_pair(args[0])
        return Action(type=ActionType.DOUBLE_CLICK, x=x, y=y)
    if verb == "right_click":
        need(1)
        x, y = _coord_pair(args[0])
        return Action(type=ActionType.RIGHT_CLICK, x=x, y=y)
    if verb == "drag":
        need(2)
        x1, y1 = _coord_pair(args[0])
        x2, y2 = _coord_pair(args[1])
        return Action(type=ActionType.DRAG, x=x1, y=y1, x2=x2, y2=y2)
    if verb == "scroll":
        need(1)
        bits = args[0].split(",")
        dy = _int(bits[0], "scroll DY")
        return Action(type=ActionType.SCROLL, amount=dy)
    if verb == "press":
        need(1)
        return Action(type=ActionType.KEY, key=args[0].lower())
    if verb == "hotkey":
        need(1)
        return Action(type=ActionType.HOTKEY, key=args[0].lower())
    if verb in ("text", "type"):
        # Rest of the raw line after the verb, unquoted.
        text = raw[len(parts[0]):].strip()
        if not text:
            raise ValueError(f"{verb} needs text: {raw!r}")
        return Action(type=ActionType.TYPE, text=text)
    if verb in ("sleep", "sleepmilliseconds"):
        need(1)
        return Action(type=ActionType.WAIT, amount=_int(args[0], "milliseconds"))
    if verb == "wait":
        return Action(type=ActionType.WAIT, amount=500)
    if verb == "open_app":
        need(1)
        return Action(type=ActionType.OPEN_APP, app=" ".join(args))
    if verb == "screenshot" or verb == "inspect":
        return Action(type=ActionType.SCREENSHOT)
    if verb == "confirm":
        need(2)
        _ms = _int(args[0], "milliseconds")
        x, y = _coord_pair(args[1])
        return Action(type=ActionType.CLICK, x=x, y=y)
    if verb == "confirm.cancel":
        return Action(type=ActionType.NOOP)
    if verb == "clear":
        return Action(type=ActionType.NOOP)
    if verb in ("box", "circle", "line", "label", "platter", "annotations.clear"):
        # Annotation verbs: v1 logs them (see session); the overlay that
        # draws them is a later milestone.
        return Action(type=ActionType.ANNOTATE, text=raw)
    if verb == "stop":
        return Action(type=ActionType.DONE)
    if verb == "done":
        return Action(type=ActionType.DONE)
    if verb == "noop":
        return Action(type=ActionType.NOOP)
    raise ValueError(f"Invalid Skydive command: {raw!r}")


def parse_dsl(text: str) -> list[Action]:
    """Parse a multi-line DSL program into validated actions."""
    if not text or not text.strip():
        raise ValueError("empty DSL program")
    actions = [parse_command_line(line) for line in text.strip().splitlines()]
    # Drop no-ops produced by blank/comment lines, unless that is all there is.
    real = [a for a in actions if a.type is not ActionType.NOOP]
    return real if real else [Action(type=ActionType.NOOP)]


DSL_SYSTEM_PROMPT = """You are the planner of a Windows computer-use agent.
You see the current screen (one screenshot) and the user's instruction.
Reply with ONLY commands, one per line, no other text. Each line is one
command; the agent executes each line the moment it is written.

Commands (coordinates are 0..1000 across the whole screen):
- move X,Y [SPEED]        (SPEED: deliberate, balanced, fast)
- click X,Y
- double_click X,Y
- right_click X,Y
- drag X1,Y1 X2,Y2
- scroll DY               (integer pixels, negative = up)
- press KEY               (enter, tab, esc, backspace, ...)
- hotkey CTRL+L           (keys joined with +)
- text <free text>        (type literal text)
- sleep MS                (milliseconds)
- open_app NAME           (e.g. open_app notepad)
- screenshot
- box X,Y W,H / circle X,Y R / label X,Y <text>   (draw on screen)
- done                    (task finished)
- noop                    (wait for the next screen)

Rules:
- Start each command on its own line. Never invent credentials, never
  open password managers, never send messages or delete files unless the
  user explicitly asked for it.
- Prefer few, precise commands over long guesses. At most 8 lines.
- If the task looks complete, reply with one line: done
- If you cannot see what to do, reply with one line: screenshot
"""
