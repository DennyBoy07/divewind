# Reverse engineering the ORIGINAL OpenAI Skydive — findings

**What this is:** a clean-room static analysis of the *public* ChatGPT
macOS app bundle that ships Skydive. No executable was run, no code was
copied, no account was used. The bundle was downloaded from OpenAI's
public CDN (the same URL Homebrew's ChatGPT cask uses), checksum-verified,
and inspected with `strings` / `file` / `plistlib` on Linux.

**What this is not:** the Freefall/OpenSkydive clones were used only as
a cross-check. Everything below was verified against the original bundle
itself unless marked [RE-DOC] (taken from OpenSkydive's published
`REVERSE_ENGINEERING.md`, which documents the same bundle).

## 1. Artifact verified

| Item | Value (verified here) |
|---|---|
| Bundle | `ChatGPT-darwin-arm64-26.1212.21740.zip` |
| Download URL | `https://persistent.oaistatic.com/codex-app-prod/ChatGPT-darwin-arm64-26.1212.21740.zip` |
| Size | 718,284,712 bytes (matches the published figure) |
| SHA-256 | `ffde48e78773064dd022d03b3e2403a935cad306ffc6437ca4a39e9385e28103` — **matches** |
| Host app | `com.openai.codex`, 26.1212.21740 |
| Skydive helper | `Resources/Skydive.app`, `com.openai.sky.dive`, build 26.1213.1002518 |
| Skydive commit | `8669f6d18f21afd95f8c96c3555a3cce6f89c687` (Info.plist + binary) |
| Skydive binary | Mach-O 64-bit arm64, 18,232,896 bytes, 77,049 strings extracted |
| SkydiveHelper | `SharedSupport/SkydiveHelper.app`, 255,040 bytes |
| LiveKitWebRTC | `Skydive.app/.../Frameworks/LiveKitWebRTC.framework`, 12,366,912 bytes |
| Feature flags (Info.plist) | `SkydiveSupportsBackgroundLaunch/HostReturn/SettingsHelper/WorkspaceLaunch` — all true |
| DeadAir keepalive | `Resources/.../DeadAir.m4a` present |
| Feature gate | `codex-app-skydive` found in `app.asar` (Electron host) |

## 2. Protocol — verified in the original binary

Data-channel header `Skydive/1.0 (macOS)` and `Skydive/1.0 (macOS)
SkydiveEvents/1` are present. Event names found in the binary:

| Event | Found |
|---|---|
| `computer.commands` / `computer.command.results` | yes |
| `computer.safety.started` / `computer.safety.finished` | yes |
| `computer.label.updated` / `annotations.clear` | yes |
| `computer.inspect.started`, `computer.input.nack`, `inspection_pending` | yes |
| `session.created`, `session.history`, `state_checkpoint`, `state_revision` | yes |
| `task.activate`, `task.dismiss`, `task.finish` | yes |
| `memory.attachment`, `input.text.append`, `telemetry.report` | yes |
| `batch_seq`, `command_id` (7×), `client_event_id` family | yes |
| Signaling `https+skydive-v1`, `Skydive WebRTC reservation v1` | yes |
| Endpoints `/backend-api/tbo/primary`, `/backend-api/wham/usage` | yes |

## 3. Action DSL — verified in the original binary

Grammar strings found verbatim:

- `Start each command on its own line.`
- `Invalid Skydive command.` (2×)
- `Use move X,Y [SPEED].` (+ `Use move X,Y with two finite coordinates…`)
- `Use release before confirm.`
- Verbs: `scrollDY`, `sleepMILLISECONDS`, `confirm.cancel`, `task.dismiss`,
  `task.finish`, `canvas.list`, `drawing_id`; speed presets `deliberate`,
  `balanced`, `fast`.

This is the language Divewind's `divewind/dsl.py` implements (our own
parser, same observed grammar).

## 4. Safety & interrupt — verified in the original binary

- `GuardianCheck`, `Checking this action for safety`,
  `Action blocked by auto-review` — the two-tier safety stack's
  client-side strings.
- `Escape pressed twice`, `Blocked or interrupted by user input.` —
  the interrupt contract.
- Sensitive-app references: `bitwarden`, `dashlane`, `com.lastpass`,
  `proton`, `keychain` found. `1Password`/`agilebits` string **not**
  found in this binary (may live in another binary or be referenced by
  bundle id elsewhere) — noted as partially verified.
- Input implementation: `AXUIElement` (46×), `CGEventPost` (4×),
  `IOHIDPostEvent` (4×).

## 5. Media plane — verified in the original binary

- `ScreenCaptureKit` (4×), `VideoToolbox` (4×), `LiveKit` present.
- `48 kHz stereo` audio string present; `DeadAir.m4a` asset present.
- `Skydive RemoteScreen` (remote desktop v2) present.
- `skydive-recordings`, `skydive.systemPrompt` settings keys present.

## 6. What was NOT recovered (honest limits)

- No SDP/TURN details, no protobuf field numbers, no server-side model
  loop or exact system prompt (server-supplied).
- No proprietary model weights, no approval-policy code.
- The wire protocol was verified at the string/event level only — no
  live session was captured (that would need a Mac running Skydive
  plus a packet capture, the way Freefall's author did it behaviorally).
- The `app.asar` Electron bundle was only grepped, not unpacked.

## 7. Source priority used in this project

1. **Original bundle** (this document) — primary source for the
   protocol, DSL grammar, safety and interrupt contracts.
2. **OpenSkydive `REVERSE_ENGINEERING.md`** — protocol reference and
   cross-check; its claims were re-verified above where checkable.
3. **Freefall README** — behavioral cross-check only (planner/decision
   model split, dry-run default, Esc×2). No code taken from it.

## 8. How to reproduce

```bash
curl -L -o ChatGPT-darwin-arm64-26.1212.21740.zip \
  https://persistent.oaistatic.com/codex-app-prod/ChatGPT-darwin-arm64-26.1212.21740.zip
sha256sum ChatGPT-darwin-arm64-26.1212.21740.zip
# expect ffde48e78773064dd022d03b3e2403a935cad306ffc6437ca4a39e9385e28103
unzip -q ChatGPT-darwin-arm64-26.1212.21740.zip -d bundle
strings -a bundle/ChatGPT.app/Contents/Resources/Skydive.app/Contents/MacOS/Skydive \
  | grep -F "computer.commands"
```
