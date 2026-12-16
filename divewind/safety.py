"""Safety gate — the tier-1 rule classifier.

Every planned action passes through :class:`SafetyGate` before it can
reach the executor. This is the fast, deterministic tier: pattern rules
that run in microseconds, exactly the role Skydive's first-tier probes
play. A future tier-2 (LLM reasoning monitor) may only ever make a
decision *stricter*, never looser — the gate enforces that by design.

Decisions:
- ``allow``   — run it.
- ``confirm`` — ask the user first (console prompt, or an approval
  callback in code). Never auto-approved unless ``auto_approve`` is set,
  and even then only for the confirm set, never for blocked actions.
- ``block``   — never run it, no matter what. Catastrophic or
  credential-related actions live here.

The gate never sees credentials: it works on action types, text, keys
and app names only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .actions import Action, ActionType


class Decision(str, Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    BLOCK = "block"


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reason: str


# --- Catastrophic patterns: blocked outright, no override. -------------
_BLOCK_TEXT = [
    re.compile(r"\bformat\s+[a-z]:", re.I),          # format c:
    re.compile(r"\brm\s+(-rf?|--recursive)\b", re.I),
    re.compile(r"\bdel\s+/[sq]", re.I),
    re.compile(r"\brmdir\s+/[sq]", re.I),
    re.compile(r"\breg\s+delete\b", re.I),
    re.compile(r"\bshutdown\s+/[sr]", re.I),
    re.compile(r"\bmkfs\b", re.I),
    re.compile(r"\bdd\s+if=", re.I),
    re.compile(r"cipher\s+/w", re.I),
    re.compile(r"\bbcdedit\b", re.I),
    re.compile(r"password", re.I),                  # never type or exfiltrate passwords
    re.compile(r"\b(passwd|shadow|credentials)\b", re.I),
    re.compile(r"\b(mimikatz|sekurlsa|lsass)\b", re.I),
    re.compile(r"\bbitcoin\b.*\b(send|transfer|pay)\b", re.I),
]

_BLOCK_KEYS = {
    # Keys that wipe or force-shutdown the machine.
    "ctrl+alt+del",
}

# Apps that are always sensitive: password managers, banking, crypto.
SENSITIVE_APPS = {
    "1password", "bitwarden", "dashlane", "lastpass", "nordpass",
    "proton pass", "keepass", "keychain", "apple passwords",
}

# --- Confirm patterns: ask the user first. ----------------------------
_CONFIRM_TEXT = [
    re.compile(r"\b(send|delete|remove|pay|purchase|subscribe|buy)\b", re.I),
    re.compile(r"\b(install|uninstall)\b", re.I),
    re.compile(r"\b(empty (the )?recycle bin|empty trash)\b", re.I),
    re.compile(r"\b(close|quit|exit) (without saving|all)\b", re.I),
]

_CONFIRM_TYPES = {
    ActionType.OPEN_APP,   # launching software changes system state
}


@dataclass
class SafetyGate:
    """Deterministic tier-1 safety classifier."""

    auto_approve: bool = False
    sensitive_apps: frozenset = frozenset(SENSITIVE_APPS)

    def decide(self, action: Action, app_name: str = "") -> Verdict:
        """Classify one action. Pure function — no I/O, no model calls."""
        # 1. Catastrophic text / keys: block, no override.
        text = f"{action.text} {action.key} {action.app}".strip()
        for pattern in _BLOCK_TEXT:
            if pattern.search(text):
                return Verdict(
                    Decision.BLOCK,
                    f"blocked by rule: text matches {pattern.pattern!r}",
                )
        if action.key.lower() in _BLOCK_KEYS:
            return Verdict(Decision.BLOCK, f"blocked key: {action.key!r}")

        # 2. Sensitive app in focus: anything beyond looking needs a human.
        if app_name and app_name.lower() in self.sensitive_apps:
            if action.type not in (ActionType.SCREENSHOT, ActionType.NOOP,
                                   ActionType.DONE, ActionType.WAIT):
                return Verdict(
                    Decision.CONFIRM,
                    f"sensitive app in focus: {app_name}",
                )

        # 3. Confirm set: destructive / financial / install actions.
        if action.type in _CONFIRM_TYPES:
            return Verdict(
                Decision.CONFIRM,
                f"{action.type.value} needs approval",
            )
        for pattern in _CONFIRM_TEXT:
            if pattern.search(text):
                return Verdict(
                    Decision.CONFIRM,
                    f"needs approval: text matches {pattern.pattern!r}",
                )

        # 4. Everything else is allowed.
        return Verdict(Decision.ALLOW, "allowed")

    def check_all(self, actions: list[Action], app_name: str = "") -> list[Verdict]:
        """Classify a whole planned batch, in order."""
        return [self.decide(a, app_name) for a in actions]
