"""Interruption: the user always wins.

Skydive's rule, adopted here: any physical input takes control back.
v1 implements the two mechanisms that work without a native hook:

- **Double-Esc within 1 second** stops the run (the Esc key is watched
  on a background thread on Windows via ``msvcrt``).
- **Ctrl+C / SIGINT** stops the run anywhere (signal handler).

A low-level keyboard/mouse hook (WH_KEYBOARD_LL / WH_MOUSE_LL) that
pauses the agent on *any* physical input is a documented next step; the
:func:`watch_physical_input` hook point is where it plugs in.
"""

from __future__ import annotations

import signal
import sys
import threading
import time


class InterruptFlag:
    """Thread-safe stop flag shared by the session, the watcher and signals."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self.reason: str = ""

    def request(self, reason: str = "interrupted") -> None:
        self.reason = reason
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._event.wait(timeout)


def install_signal_handlers(flag: InterruptFlag) -> None:
    """Ctrl+C / SIGINT (and SIGTERM where available) set the flag."""

    def _handler(signum, frame):  # noqa: ANN001, ANN202
        flag.request(f"signal {signum}")

    signal.signal(signal.SIGINT, _handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handler)


class EscWatcher(threading.Thread):
    """Watches for Esc pressed twice within 1 second (Windows: msvcrt).

    On non-Windows platforms the thread starts and immediately exits —
    there is no portable console Esc key to poll, and SIGINT still works.
    """

    DOUBLE_ESC_WINDOW = 1.0

    def __init__(self, flag: InterruptFlag) -> None:
        super().__init__(daemon=True, name="esc-watcher")
        self.flag = flag
        self._last_esc = 0.0

    def _note_esc(self) -> None:
        now = time.monotonic()
        if now - self._last_esc <= self.DOUBLE_ESC_WINDOW:
            self.flag.request("Escape pressed twice")
        self._last_esc = now

    def run(self) -> None:
        if sys.platform != "win32":
            return
        try:
            import msvcrt
        except ImportError:
            return
        while not self.flag.is_set():
            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch == b"\x1b":  # Esc
                    self._note_esc()
            time.sleep(0.05)


def watch_physical_input(flag: InterruptFlag) -> None:
    """Hook point for a future low-level input hook.

    v1: no-op. The design: a WH_KEYBOARD_LL / WH_MOUSE_LL hook would
    call ``flag.request("user took the mouse/keyboard")`` on the first
    physical event, pausing the agent mid-action. Until then, double-Esc
    and Ctrl+C are the interrupt paths.
    """
    return None
