# Divewind — a free, open-source Windows computer-use agent

Talk or type, it sees your screen and does the work. A Skydive-class
agent for **Windows**: screen capture, a planner model, a safety gate,
and a mouse/keyboard executor — with dry-run by default and Esc×2 to
stop it at any time.

**Free and model-agnostic.** Any OpenAI-compatible endpoint works; local
Ollama is the default, so it costs nothing to run. No paid API, no paid
model, no telemetry.

> Divewind is an independent open-source project. It is not affiliated
> with, endorsed by, or sponsored by OpenAI. "Skydive" is named only to
> identify the product whose public architecture we studied. All code
> here is our own clean-room implementation.

## Status (v0.1.0 — honest)

**What works today**
- Full agent loop: capture → plan → safety gate → execute → verify,
  with a step budget and a JSONL run log with per-step timings.
- **The original's command language:** the Skydive line-DSL
  (`move/click/drag/scroll/press/text/type/hotkey/sleep/confirm/...`)
  is implemented in `divewind/dsl.py`, verified string-by-string
  against the original ChatGPT macOS bundle (see
  [RESEARCH_ORIGINAL.md](RESEARCH_ORIGINAL.md)).
- **Streaming execution:** `--stream` runs each DSL line the moment it
  arrives from the model, instead of waiting for a full plan.
- Mock planner (offline, scripted) and an OpenAI-compatible planner
  (Ollama default) that reads the screen and returns JSON actions.
- Custom instructions (`custom_instructions` in config) sent every turn.
- Safety gate: deterministic tier-1 rules — destructive and
  credential-related actions are blocked outright; sends, deletes,
  payments and installs need approval. Dry-run is the default.
- Interrupt: double-Esc within 1 second, or Ctrl+C, stops the run.
- `divewind doctor` checks your setup and says plainly what is missing.
- `divewind demo` runs the whole loop with no model and no key.
- Tests run on Linux and on GitHub Actions' free Windows runners.

**What does NOT work yet**
- Live execution only on real Windows with `pyautogui` installed; on
  Linux/macOS the agent runs in dry-run (it logs, it never clicks).
- No true realtime omni model (no WebRTC, no audio-token streaming).
  Voice input is text-first; local faster-whisper transcription of a
  WAV file is supported, live microphone capture is not yet.
- No accessibility-tree grounding — v1 acts on screenshots and
  coordinates only, so it can mis-click on dense screens.
- No physical-input hook yet: touching the mouse does not pause the
  agent mid-action (double-Esc / Ctrl+C do).
- No on-screen annotation overlay yet (planned: Tk click-through layer).

See [BLUEPRINT.md](BLUEPRINT.md) for the full architecture, the
Windows mapping, and the roadmap — including the **Level 1 parity
checklist**: 20 original Skydive capabilities, each marked done /
partial / not yet, with Level 2 additions kept strictly separate until
Level 1 is reached. The evidence for the parity list is in
[RESEARCH_ORIGINAL.md](RESEARCH_ORIGINAL.md): the public ChatGPT macOS
bundle (SHA-256 verified) dissected with `strings` on Linux.

## Quick start (Windows)

```powershell
# 1. Python 3.11+ and Ollama (free, local models)
#    https://ollama.com/download — then:
ollama pull qwen2.5-vl:7b
ollama serve

# 2. Get Divewind
git clone https://github.com/<your-org>/divewind.git
cd divewind
pip install -r requirements.txt

# 3. Check your setup
python -m divewind doctor

# 4. Try the demo (no model, no key, nothing moves)
python -m divewind demo

# 5. Dry-run a real task (planner runs, nothing executes)
python -m divewind run "open Notepad and type hello"

# 6. Go live (Windows only — you will be asked to confirm first)
python -m divewind run "open Notepad and type hello" --live
```

Press **Esc twice** (within 1 second) or **Ctrl+C** to stop a live run.

## Configuration

Copy `divewind.toml` and edit it, or set `DIVEWIND_*` environment
variables. The important ones:

| Setting | Default | Meaning |
|---|---|---|
| `provider` | `ollama` | `ollama` / `openai_compatible` / `mock` |
| `base_url` | `http://localhost:11434/v1` | any OpenAI-compatible endpoint |
| `model` | `qwen2.5-vl:7b` | vision model for the planner |
| `dry_run` | `true` | `true` = log only; `--live` to act |
| `max_steps` | `25` | planner rounds per task |

## How the GitHub Actions Windows test works

`.github/workflows/windows-test.yml` runs `pytest` on
`windows-latest` (Python 3.11 and 3.12) on every push/PR, plus the
`divewind demo` smoke test. It uses GitHub's free runners — no Windows
machine of your own is needed. The tests that need a real display or
real input either use mocks or assert the executor refuses to run
outside Windows, so the suite is green on both Linux and Windows.

Run the same suite locally:

```bash
python -m pytest -q
```

## Architecture (one paragraph)

The session loop captures the screen (`mss`, change-gated), sends the
latest frame plus your instruction to the planner (Ollama by default),
parses the returned JSON actions, passes each one through the safety
gate (block / confirm / allow), executes the allowed ones with
`pyautogui`, then captures a fresh frame so the planner can verify.
Every step lands in a local JSONL run log with timing clocks. See
[BLUEPRINT.md](BLUEPRINT.md).

## Safety

- **Dry-run by default.** Nothing moves unless you pass `--live` and
  confirm.
- **Blocked outright:** formatting, `rm -rf`, `del /s`, registry
  deletes, shutdown, credential access, and similar. No override.
- **Needs approval:** sending, deleting, paying, installing, opening
  apps, acting inside password managers.
- **Privacy:** frames and transcripts stay on your machine except what
  you send to your chosen model endpoint. No telemetry, no account.

## License

MIT. See `LICENSE` (to be added on first GitHub publish).
