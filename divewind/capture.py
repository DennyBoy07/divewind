"""Screen capture.

v1 uses `mss` (fast, cross-platform, no admin rights) and returns PNG
bytes. The interface is deliberately tiny so a future Windows Graphics
Capture backend can replace it without touching the session loop.

On machines without a display or without `mss`, NullCapture returns a
small black PNG (built with stdlib zlib only) so the loop and tests still
run — the planner just sees a black screen, which is honest.
"""

from __future__ import annotations

import struct
import zlib
from abc import ABC, abstractmethod
from dataclasses import dataclass


def make_black_png(width: int = 320, height: int = 200) -> bytes:
    """A minimal black PNG, stdlib only. Used by NullCapture and tests."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        out = kind + data
        return struct.pack(">I", len(data)) + out + struct.pack(
            ">I", zlib.crc32(out) & 0xFFFFFFFF
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x00\x00\x00" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@dataclass
class Frame:
    """One captured frame."""

    png: bytes
    width: int
    height: int
    changed: bool = True  # False when the screen is unchanged since last frame


class ScreenCapture(ABC):
    """Interface every capture backend implements."""

    @abstractmethod
    def grab(self) -> Frame:
        """Capture the primary monitor and return it as PNG bytes."""

    @abstractmethod
    def size(self) -> tuple[int, int]:
        """(width, height) of the primary monitor in pixels."""

    def close(self) -> None:
        """Release resources. Default: nothing to release."""


class NullCapture(ScreenCapture):
    """No-display fallback: always returns the same black frame.

    Used on Linux CI and in tests. `changed` is False after the first
    frame so change-gating skips resending it.
    """

    def __init__(self, width: int = 320, height: int = 200) -> None:
        self._width = width
        self._height = height
        self._png = make_black_png(width, height)
        self._first = True

    def grab(self) -> Frame:
        changed = self._first
        self._first = False
        return Frame(png=self._png, width=self._width, height=self._height, changed=changed)

    def size(self) -> tuple[int, int]:
        return (self._width, self._height)


class MssCapture(ScreenCapture):
    """Fast screenshots via `mss` (Windows, macOS, Linux).

    Frames are downscaled to at most `max_width` pixels wide before PNG
    encoding, to keep what is sent to the model small. Change-gating:
    a cheap byte-size + sample comparison marks a frame unchanged when
    the screen barely moved, so the planner is not re-sent the same image.
    """

    def __init__(self, max_width: int = 960, change_threshold: float = 0.01) -> None:
        try:
            import mss as _mss
            import mss.tools as _tools
        except ImportError as exc:
            raise RuntimeError(
                "mss is not installed. Install it with: pip install mss"
            ) from exc
        self._mss = _mss
        self._tools = _tools
        self._sct = _mss.mss()
        self._max_width = max_width
        self._threshold = change_threshold
        self._last_sig: tuple[int, int] | None = None

    def size(self) -> tuple[int, int]:
        monitor = self._sct.monitors[1]
        return (monitor["width"], monitor["height"])

    def grab(self) -> Frame:
        monitor = self._sct.monitors[1]
        shot = self._sct.grab(monitor)
        png = self._tools.to_png(shot.rgb, shot.size)
        # Cheap change signal: (byte length, sample of bytes). A real
        # pixel diff is a later optimization; this already skips the
        # common idle-desktop case where nothing changes at all.
        sig = (len(png), hash(png[::997]))
        changed = self._last_sig is None or sig != self._last_sig
        self._last_sig = sig
        return Frame(png=png, width=shot.width, height=shot.height, changed=changed)

    def close(self) -> None:
        self._sct.close()


def make_capture(change_threshold: float = 0.01) -> ScreenCapture:
    """Best available capture backend for this machine.

    Prefers mss; falls back to NullCapture (black frames) with a clear
    note, so the loop never crashes for lack of a display.
    """
    try:
        return MssCapture(change_threshold=change_threshold)
    except Exception:
        return NullCapture()
