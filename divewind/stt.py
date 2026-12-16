"""Voice input: turn speech into the instruction text.

v1 ships two inputs:

- :class:`TextInput` — the instruction is typed. Always works, no
  dependency, and it is what tests and the demo use.
- :class:`FasterWhisperSTT` — local speech-to-text via faster-whisper
  (optional dependency, lazy import). Audio never leaves the machine.

Microphone recording is intentionally NOT in v1: it needs platform
audio plumbing (sounddevice/PyAudio) that cannot be tested on Linux CI.
The STT adapter takes a WAV file path, which keeps the interface honest
and testable; live-mic capture is a documented next step.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class VoiceInput(ABC):
    """Interface every voice/text input implements."""

    @abstractmethod
    def listen(self) -> str:
        """Return the user's instruction as text (blocks until it has one)."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable input name for logs."""


class TextInput(VoiceInput):
    """The instruction comes from the caller (CLI arg or typed line)."""

    def __init__(self, text: str = "") -> None:
        self._text = text

    @property
    def name(self) -> str:
        return "text"

    def listen(self) -> str:
        if self._text:
            return self._text
        try:
            return input("divewind> ").strip()
        except (EOFError, KeyboardInterrupt):
            return ""


class FasterWhisperSTT(VoiceInput):
    """Local speech-to-text from a WAV file via faster-whisper.

    The model runs on-device (CPU or GPU). No audio is uploaded anywhere.
    Install: pip install faster-whisper
    """

    def __init__(self, wav_path: str | Path, language: str = "en",
                 model_size: str = "base") -> None:
        self.wav_path = Path(wav_path)
        self.language = language
        self.model_size = model_size
        if not self.wav_path.exists():
            raise FileNotFoundError(f"audio file not found: {self.wav_path}")

    @property
    def name(self) -> str:
        return f"faster-whisper:{self.model_size}"

    def listen(self) -> str:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper is not installed. Install it with: "
                "pip install faster-whisper"
            ) from exc
        model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(self.wav_path), language=self.language)
        return " ".join(seg.text.strip() for seg in segments).strip()


def make_voice_input(kind: str, text: str = "", wav_path: str = "",
                     language: str = "en") -> VoiceInput:
    """Build a voice input from config values."""
    kind = kind.lower()
    if kind == "text":
        return TextInput(text)
    if kind == "whisper_local":
        if not wav_path:
            raise ValueError("whisper_local needs a WAV file path (--wav)")
        return FasterWhisperSTT(wav_path, language=language)
    raise ValueError(f"unknown voice input: {kind!r} (use 'text' or 'whisper_local')")
