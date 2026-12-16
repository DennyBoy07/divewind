# Divewind — a free, open-source Windows computer-use agent

**Project name:** Divewind (our own name; not affiliated with, endorsed by, or
sponsored by OpenAI. "Skydive" is used only to identify the product we studied.)

**Goal:** a Skydive-class voice + screen computer-use agent for **Windows**,
free and open source, model-agnostic (any OpenAI-compatible endpoint, local
Ollama by default). v1 is a working skeleton: the full loop runs, with a mock
planner and dry-run mode, so the architecture is proven end to end on Linux
and the Windows path is ready to execute on a real Windows PC.

## 1. What we studied (research summary)

**Primary source: the original bundle itself.** We downloaded the
public ChatGPT macOS app bundle (26.1212.21740), verified its SHA-256,
and statically dissected `Skydive.app` / `SkydiveHelper` / LiveKitWebRTC
with `strings`/`file`/`plistlib` on Linux. Every protocol string, DSL
verb, safety string and interrupt string in this blueprint was checked
against that bundle. Full evidence: [RESEARCH_ORIGINAL.md](RESEARCH_ORIGINAL.md).
Freefall/OpenSkydive were used only as a cross-check, never as the
thing to copy.

### OpenAI Skydive (launched 14 Dec 2026, macOS only)
- A voice-driven computer-use agent inside the ChatGPT Mac app. Streams a
  **live video feed of the whole desktop** plus the user's **voice as audio
  tokens** into one model (GPT-6.1 Terra). The model sees, listens, thinks
  and acts at the same time, and often starts the first step before the user
  finishes speaking. Claimed 17× faster response (Default tier) and 26×
  (Fastest tier) vs. the old screenshot-loop computer use, same base model.
- Actions arrive as a **line-oriented command DSL** over a data channel
  (`move X,Y [SPEED]`, `click`, `drag`, `scroll`, `press`, `text`, `type`,
  `hotkey`, `sleep`, `confirm`, `stop`, `inspect`, plus a drawing/ink DSL
  for on-screen annotations). Commands are parsed and executed
  incrementally as they stream in — never waiting for a full response.
- **Interruption is first-class:** moving the mouse or typing takes control
  back instantly; double-Esc (within 1s) or Stop halts everything; held keys
  and mouse buttons are released on stop.
- **Safety:** a two-tier synchronous system — cheap fast first-tier probes
  for every action, escalating flagged items to a second-tier reasoning
  monitor. Sensitive actions (sending messages, permanently deleting files,
  payments, passwords, installing software) pause for human review
  (confirm handshake). Sensitive-app lists (password managers, terminals,
  browsers) get extra scrutiny.
- **Media plane:** ScreenCaptureKit → VideoToolbox H.264/HEVC → WebRTC
  (LiveKit fork); 48 kHz stereo mic + system audio → Opus → WebRTC.
- **Privacy:** screen video and audio are streamed, not stored by default.

### Freefall (Walid Boulanouar, MIT, 15 Dec 2026)
- macOS voice + screen agent; claims a working version in ~30 minutes by
  using Skydive itself plus a packet-capture tool to see the API/streaming
  logic. 4,000+ GitHub stars on day one. Windows/Linux "in preview".
- Architecture worth borrowing (as ideas, not code): screen stream +
  partial voice transcripts → **planner model** (one command per line) +
  **fast decision model** for bounded questions (is this for me? is the
  step done? is this risky?) → **safety gate** → executor; each command
  runs the moment its line is complete. Dry-run is the default; `--live`
  is required to actually act. `doctor` command checks setup. Six clocks
  of timing logged per action (observation, transport, inference, dispatch,
  app response, feedback).

### OpenSkydive (wr-web, Apache-2.0)
- Clean-room static analysis of the public ChatGPT macOS bundle, documented
  in `docs/REVERSE_ENGINEERING.md` (our main source). Windows first-class
  in their design (SendInput / mss / Tk overlay); virtual demo desktop runs
  anywhere. Their honest gaps list is our roadmap input: model quality,
  WebRTC transport, true simultaneous audio+video tokens, accessibility-tree
  grounding, physical-input hook.

### The Windows gap (why this project exists)
- Freefall is macOS-only; Windows is "in progress". OpenSkydive's Windows
  support is best-effort. No mature, free, Windows-first Skydive-class
  agent exists yet. Windows is also the largest desktop audience.

## 2. Two levels — in order (Denny's rule)

**Level 1: reach the original.** Match Skydive's level exactly, one
capability at a time, before anything new is added. **Level 2 comes
only after Level 1 is reached:** add/edit features based on public
demand (Windows support itself is the first Level 2 addition, since
the original is Mac-only).

### Level 1 parity checklist (original capability → Divewind v1 status)

| # | Original capability (verified in the bundle — see RESEARCH_ORIGINAL.md) | v1 status |
|---|---|---|
| 1 | Live desktop video stream to the model | **Partial** — `mss` stills at configurable FPS, change-gated; no WebRTC/H.264 yet |
| 2 | Voice as audio tokens into the model | **Partial** — text-first; local faster-whisper WAV transcription; no live-mic streaming |
| 3 | Model starts acting before the user finishes speaking | **Partial** — streaming DSL execution (`--stream`) executes each line as it arrives; no partial-transcript trigger yet |
| 4 | Line-oriented command DSL (`move/click/drag/scroll/press/text/type/hotkey/sleep/confirm/stop/inspect/clear/canvas/...`) | **Done** — `divewind/dsl.py` implements the observed grammar, with tests |
| 5 | Streaming action execution (commands run as they stream) | **Done** — `plan_stream()` (SSE) + session streaming mode |
| 6 | On-screen annotations/ink (`box/circle/line/label`, 32 canvases) | **Partial** — `annotate` action parsed + logged; overlay that draws it is later |
| 7 | Two-tier safety (fast probes → reasoning monitor) | **Partial** — tier-1 rule classifier done; tier-2 LLM monitor is later |
| 8 | Confirm handshake before sensitive actions (send/delete/pay/install/password) | **Done** — gate `confirm` + approval callback / console prompt |
| 9 | Catastrophic actions blocked outright | **Done** — block set, no override, even with auto-approve |
| 10 | Interrupt: Esc×2 within 1s, Stop, user input takes over | **Partial** — Esc×2 watcher + Ctrl+C done; physical-input hook is later |
| 11 | Custom instructions (`skydive.systemPrompt`) | **Done** — `custom_instructions` config, sent every turn |
| 12 | Cursor speed presets (deliberate/balanced/fast) | **Partial** — `move` accepts SPEED in the DSL; executor pacing is fixed for now |
| 13 | Memory / notes / task history (SQLite, `memory.md`) | **Not yet** — JSONL run log only; SQLite store is later |
| 14 | Session/task system with checkpoints + crash recovery | **Not yet** — single-run sessions only |
| 15 | Usage guard / allowance pause | **Partial** — step budget + run log; token accounting is later |
| 16 | Remote desktop mode ("Skydive RemoteScreen v2") | **Not yet** |
| 17 | System-audio capture (48 kHz mic + system mix) | **Not yet** |
| 18 | Accessibility-tree grounding (AX elements, not just pixels) | **Not yet** — screenshots + coordinates only |
| 19 | Onboarding / practice exercises | **Not yet** — `doctor` + `demo` cover setup instead |
| 20 | Model quality (GPT-6.1 Terra realtime harness) | **Not yet, by design** — model-agnostic; parity here means *any* frontier vision model via the same protocol, or a fine-tuned open model later |

### Level 2 additions (only after Level 1) — NOT in v1

- Windows support (the original is Mac-only) — **this is the project's
  reason to exist, but it is built on top of Level 1 parity, not
  instead of it.**
- Any-model support (Ollama / OpenRouter / local) — **done in v1
  plumbing** (provider interface), kept because it costs nothing.
- Background mode (act inside another app without moving the user's cursor).
- Windows Hello approval instead of Touch ID.
- Tk overlay for annotations; WebRTC transport; low-level input hook.

### v1 vs later (summary)

| Capability | v1 (this build) | Later |
|---|---|---|
| Screen capture | `mss` (fast, cross-platform) at configurable FPS; change-gated frames | Windows Graphics Capture API for lower latency + system audio |
| Voice input | Text command (always works) + faster-whisper local STT adapter (optional dep) | Streaming mic, partial transcripts, realtime omni provider |
| Planner | OpenAI-compatible chat client (Ollama default `qwen2.5-vl` / any vision model); **mock planner** for offline tests and demo; **streaming DSL mode** (`--stream`) | Decision model for bounded questions |
| Action language | JSON actions + **Skydive-style line DSL** (both parsed and validated) | Drawing/ink execution on the overlay |
| UI understanding | Screenshots + coordinates only (honest limit); optional pywinauto/uiautomation hook point | Accessibility-tree grounding (`find` by name/role) before falling back to coordinates |
| Executor | `pyautogui` on Windows; safe no-op stub on Linux (dry-run) | Native `SendInput` via ctypes for lower latency + reliability |
| Safety gate | Rule-based tier-1 classifier (destructive/sensitive patterns) + approval callback; dry-run default; nothing executes without `--live` | Optional LLM tier-2 monitor; persistent per-app approval policy |
| Interrupt | Esc key watcher (double-Esc within 1s); Ctrl+C; any `--live` run stops on Esc | Global low-level hook: physical mouse/keyboard input pauses the agent |
| Overlays | Log-only annotations in v1 (what would be drawn, where) | Tk click-through overlay: circles, arrows, labels with TTL |
| Logging | Structured JSONL run log: per-action timings (capture → plan → gate → execute → verify) | `replay`/`bench` commands like Freefall's six clocks |
| Platform | Windows-first; all Windows imports isolated in `divewind/windows/`; pure logic testable on Linux | macOS/Linux best-effort |

## 3. Architecture (v1)

```
User voice/text
      │
      ▼
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  input      │────▶│   planner    │────▶│ safety gate  │
│  (text /    │     │  (Ollama /   │     │ (tier-1 rules│
│   whisper)  │     │  OpenAI-     │     │  + approval) │
└─────────────┘     │  compatible/ │     └──────┬───────┘
      ▲             │  mock)       │            │
      │             └──────────────┘            ▼
┌─────────────┐                           ┌──────────────┐
│  screen     │◀──── fresh frames ────────│  executor    │
│  capture    │     (verify after act)    │  (pyautogui  │
│  (mss)      │                           │   / stub)    │
└─────────────┘                           └──────┬───────┘
                                                 │
                                          OS (Windows)
                                                 │
Interrupt: Esc×2 / Ctrl+C ──▶ stop flag ──▶ release holds, halt
Logging: JSONL run log (timings, actions, gate decisions)
```

**The loop (one task):**
1. Capture screen frame (downscaled, JPEG/PNG bytes) + take the user's
   instruction (text, or transcribed voice).
2. Planner receives instruction + latest frame(s) and returns a list of
   actions (JSON). v1 waits for the full list; streaming execution is a
   later milestone.
3. Each action passes the **safety gate**: tier-1 rule classifier labels
   it `allow`, `confirm` (needs human approval), or `block`. Blocked
   actions never reach the executor. In dry-run mode everything is logged
   and nothing executes.
4. Executor runs allowed actions in order; after each action a fresh frame
   is captured so the planner can verify in the next round.
5. Loop until the planner returns `done`, the user interrupts (Esc×2 /
   Ctrl+C), the step budget is exhausted, or the safety gate stops the run.
6. Every step is written to the JSONL run log with timings.

**Latency tricks (from the research, adapted to v1):**
- Persistent planner session (one HTTP client, keep-alive) instead of a
  new connection per turn.
- Change-gated frames: only send a new frame to the planner when the
  screen actually changed (pixel-diff threshold).
- Execute each planned action as soon as it is available; don't wait for
  the whole plan to finish generating (streaming in a later milestone).
- Separate "thinking" from "acting": the planner plans, the executor acts,
  the gate checks — none blocks the others longer than one step.

## 4. Windows mapping

| Skydive (macOS) | Divewind v1 (Windows) | Later |
|---|---|---|
| ScreenCaptureKit | `mss` (fast screenshots) | Windows Graphics Capture (`Windows.Graphics.Capture`) |
| VideoToolbox H.264 | JPEG/PNG frames over local loop | H.264 via Media Foundation / WebRTC |
| CoreAudio 48 kHz mic+system | `sounddevice` mic (optional); faster-whisper STT | System-audio loopback (WASAPI) |
| CGEvent / IOHID input injection | `pyautogui` | `SendInput` via ctypes (user32) |
| AX accessibility tree | Screenshots + coordinates (v1) | `pywinauto` / `uiautomation` tree grounding |
| LAContext Touch ID approval | Console approval prompt (y/n) | Windows Hello / native dialog |
| Esc×2 / mouse-move interrupt | Esc key watcher thread (v1) | Low-level keyboard/mouse hook (WH_KEYBOARD_LL / WH_MOUSE_LL) |
| Electron host + helper app | Single Python package + CLI | Optional tray app (Tk) |
| SQLite tasks/history | JSONL run log (v1) | SQLite session/task store |

## 5. Module list

```
divewind/
  __init__.py          package marker, version
  __main__.py          `python -m divewind` entry point
  config.py            Config dataclass + TOML/JSON loading, model endpoint selection
  actions.py           Action model: types, validation, JSON parsing (planner output)
  dsl.py               Skydive-style line-DSL parser (observed grammar) + DSL system prompt
  capture.py           ScreenCapture interface; MssCapture (Windows/any); NullCapture (tests/Linux)
  planner.py           Planner interface; MockPlanner; OpenAICompatiblePlanner (Ollama default, stdlib http, plan + plan_stream)
  stt.py               VoiceInput interface; TextInput; FasterWhisperSTT (optional dep, lazy import)
  safety.py            Tier-1 rule classifier, risk levels, approval callback, sensitive-app list
  executor.py          Executor interface; PyAutoGuiExecutor (Windows); DryRunExecutor (logs only); NullExecutor (tests)
  interrupt.py         InterruptFlag; EscWatcher (keyboard thread, Windows); signal handling
  session.py           The agent loop: capture → plan → gate → execute → verify; step budget; run log; streaming mode
  logging_setup.py     JSONL run logger + timing clocks
  cli.py               CLI: `run`, `doctor`, `demo` commands (argparse)
tests/
  test_actions.py      parsing + validation of planner output
  test_dsl.py          DSL line parser (Skydive grammar)
  test_safety.py       safety gate: allow/confirm/block decisions
  test_executor.py     executor with mocked backend
  test_session.py      loop with mock planner + null executor (dry-run)
  test_streaming.py    streaming planner + session streaming mode
  test_config.py       config loading + defaults
.github/workflows/
  windows-test.yml     pytest on windows-latest (Python 3.11/3.12)
```

## 6. Safety & legal notes (design constraints)

- **Dry-run by default.** Nothing touches the OS unless `--live` is passed
  and the user confirms.
- **Never execute:** destructive commands (format, `rm -rf`, registry
  edits, `del /s`), credential exfiltration, or actions in password
  managers / banking apps without explicit approval. The tier-1 rules
  block the catastrophic set outright.
- **Clean-room:** this codebase is written from the public architecture
  description. No OpenAI code, assets, branding or trademarks are used.
  The name Divewind is our own.
- **Privacy:** frames and transcripts stay on the local machine except
  what the user explicitly sends to their chosen model endpoint. No
  telemetry. The run log is local only.
- **Honest limits:** v1 has no true realtime omni model, no WebRTC, no
  accessibility-tree grounding, and no physical-input hook. Those are
  documented gaps, not hidden ones.
