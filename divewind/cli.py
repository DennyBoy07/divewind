"""Command line interface.

Commands:
  divewind run "open Notepad and type hello" [--live] [--provider ...]
  divewind demo        -- mock planner, dry-run, no model needed
  divewind doctor      -- check platform, deps, and Ollama reachability

Dry-run is the default for `run`. Pass --live to actually move the
mouse and keyboard — only on Windows, and only after a confirmation
prompt (unless --yes is also passed).
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .capture import make_capture
from .config import Config
from .executor import DryRunExecutor, make_executor
from .interrupt import EscWatcher, InterruptFlag, install_signal_handlers
from .logging_setup import RunLogger
from .planner import make_planner
from .safety import SafetyGate
from .session import AgentSession
from .stt import make_voice_input


def _build_config(args: argparse.Namespace) -> Config:
    cfg = Config.from_env()
    if getattr(args, "config", None):
        cfg = Config.from_file(args.config)
    overrides = {
        "provider": getattr(args, "provider", None),
        "model": getattr(args, "model", None),
        "max_steps": getattr(args, "steps", None),
    }
    if getattr(args, "live", False):
        overrides["dry_run"] = False
    return cfg.merge_cli(**overrides)


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = _build_config(args)
    if args.wav:
        voice = make_voice_input("whisper_local", wav_path=args.wav,
                                 language=cfg.stt_language)
        instruction = voice.listen()
    elif args.text:
        instruction = " ".join(args.text)
    elif sys.stdin.isatty():
        instruction = make_voice_input("text").listen()
    else:
        print("ERROR: no instruction given and stdin is not interactive. "
              "Pass the instruction as an argument, e.g.:\n"
              '  divewind run "open Notepad and type hello"')
        return 2
    if not instruction:
        print("No instruction given. Nothing to do.")
        return 2

    live = not cfg.dry_run
    if live:
        if sys.platform != "win32":
            print("ERROR: --live needs Windows. This machine reports "
                  f"{sys.platform!r}. Run without --live for a dry-run.")
            return 2
        if not args.yes:
            if not sys.stdin.isatty():
                print("ERROR: --live needs an interactive terminal to confirm.")
                return 2
            answer = input(
                "LIVE MODE: Divewind will move your mouse and type.\n"
                "Press Esc twice anytime to stop it.\n"
                "Continue? [y/N] "
            ).strip().lower()
            if answer not in ("y", "yes"):
                print("Cancelled.")
                return 0

    # Non-interactive stdin (pipes, CI, scripts) must never block on an
    # approval prompt: confirm-level actions are denied instead.
    approve = None if sys.stdin.isatty() else (lambda action: False)

    print(f"Divewind v{__version__} — planner={cfg.provider}:{cfg.model} "
          f"live={live} (dry-run={cfg.dry_run})")
    print(f"Instruction: {instruction}")

    flag = InterruptFlag()
    install_signal_handlers(flag)
    EscWatcher(flag).start()
    capture = make_capture(change_threshold=cfg.change_threshold)
    width, height = capture.size()
    executor = make_executor(live, width, height)
    logger = RunLogger(cfg.log_dir)
    session = AgentSession(
        instruction=instruction,
        planner=make_planner(cfg.provider, cfg.base_url, cfg.model, cfg.api_key,
                             custom_instructions=cfg.custom_instructions),
        capture=capture,
        executor=executor,
        gate=SafetyGate(auto_approve=cfg.auto_approve),
        logger=logger,
        interrupt=flag,
        max_steps=cfg.max_steps,
        streaming=cfg.streaming or args.stream,
        approve=approve,
    )
    try:
        result = session.run()
    finally:
        capture.close()
    print(f"\nFinished: {result.finished} — {result.stopped_reason}")
    print(f"Steps: {result.steps}, executed: {result.actions_executed}, "
          f"blocked: {result.actions_blocked}, "
          f"needed approval: {result.actions_needing_approval}")
    print(f"Run log: {logger.path}")
    return 0 if result.finished else 1


def _cmd_demo(_args: argparse.Namespace) -> int:
    """Scripted demo: mock planner opens Notepad in dry-run. No key needed."""
    print("Divewind demo — mock planner, dry-run, no model needed.")
    flag = InterruptFlag()
    install_signal_handlers(flag)
    logger = RunLogger("runs")
    executor = DryRunExecutor()
    session = AgentSession(
        instruction="open notepad",
        planner=make_planner("mock", "", ""),
        capture=__import__("divewind.capture", fromlist=["NullCapture"]).NullCapture(),
        executor=executor,
        gate=SafetyGate(),
        logger=logger,
        interrupt=flag,
        max_steps=5,
        # Demo never blocks on an approval prompt: confirm-level actions
        # are denied, the scripted planner still finishes next round.
        approve=lambda action: False,
    )
    result = session.run()
    print(f"\nDemo finished: {result.finished} — {result.stopped_reason}")
    for line in executor.log:
        print(" ", line)
    print(f"Run log: {logger.path}")
    return 0 if result.finished else 1


def _cmd_doctor(_args: argparse.Namespace) -> int:
    """Check the setup and say plainly what is missing and how to fix it."""
    import shutil
    import urllib.request

    problems: list[str] = []
    print(f"Divewind v{__version__} — doctor")
    print(f"Platform: {sys.platform} (live execution needs win32)")
    print(f"Python: {sys.version.split()[0]}")

    for module, what in (
        ("mss", "screen capture (pip install mss)"),
        ("pyautogui", "live mouse/keyboard on Windows (pip install pyautogui)"),
        ("faster_whisper", "local speech-to-text (pip install faster-whisper)"),
    ):
        try:
            __import__(module)
            print(f"  [ok] {module} — {what}")
        except ImportError:
            print(f"  [missing] {module} — {what}")
            if module in ("mss", "pyautogui"):
                problems.append(module)

    cfg = Config.from_env()
    if cfg.provider == "mock":
        print("  [ok] planner: mock (no model needed)")
    else:
        try:
            with urllib.request.urlopen(cfg.base_url + "/models", timeout=5) as resp:
                print(f"  [ok] planner endpoint reachable: {cfg.base_url} "
                      f"(HTTP {resp.status})")
        except Exception as exc:  # noqa: BLE001 - doctor reports, never crashes
            print(f"  [missing] planner endpoint {cfg.base_url}: {exc}")
            print("          Start Ollama with: ollama serve "
                  f"(and pull a vision model: ollama pull {cfg.model})")
            problems.append("planner endpoint")

    if problems:
        print("\nFix the items above, then run `divewind doctor` again.")
        return 1
    print("\nAll good. Try: divewind demo")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="divewind",
        description="Divewind — a free, open-source Windows computer-use agent.",
    )
    parser.add_argument("--version", action="version", version=f"divewind {__version__}")
    parser.add_argument("--config", default=None, help="config file (.json/.toml)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run one instruction")
    run.add_argument("text", nargs="*", help="instruction, e.g. 'open Notepad'")
    run.add_argument("--live", action="store_true",
                     help="actually move the mouse/keyboard (Windows only)")
    run.add_argument("--yes", action="store_true",
                     help="skip the live-mode confirmation prompt")
    run.add_argument("--provider", default=None,
                     help="ollama | openai_compatible | mock")
    run.add_argument("--model", default=None, help="model name for the planner")
    run.add_argument("--steps", type=int, default=None, help="max planner rounds")
    run.add_argument("--stream", action="store_true",
                     help="execute DSL lines as they stream in (faster, needs a streaming endpoint)")
    run.add_argument("--wav", default=None,
                     help="WAV file to transcribe with local Whisper instead of text")
    run.set_defaults(func=_cmd_run)

    demo = sub.add_parser("demo", help="scripted dry-run demo, no model needed")
    demo.set_defaults(func=_cmd_demo)

    doctor = sub.add_parser("doctor", help="check setup and model reachability")
    doctor.set_defaults(func=_cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
