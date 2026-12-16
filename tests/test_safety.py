"""Tests for the safety gate (tier-1 rule classifier)."""

from divewind.actions import Action, ActionType
from divewind.safety import Decision, SafetyGate


def test_plain_click_is_allowed():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.CLICK, x=100, y=100))
    assert verdict.decision is Decision.ALLOW


def test_typing_normal_text_is_allowed():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="hello world"))
    assert verdict.decision is Decision.ALLOW


def test_format_command_is_blocked():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="format c: /fs:ntfs"))
    assert verdict.decision is Decision.BLOCK


def test_rm_rf_is_blocked():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="rm -rf /"))
    assert verdict.decision is Decision.BLOCK


def test_del_system_is_blocked():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="del /s /q C:\\Windows"))
    assert verdict.decision is Decision.BLOCK


def test_password_text_is_blocked():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="my password is hunter2"))
    assert verdict.decision is Decision.BLOCK


def test_ctrl_alt_del_is_blocked():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.HOTKEY, key="ctrl+alt+del"))
    assert verdict.decision is Decision.BLOCK


def test_send_message_needs_confirmation():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="send the report to Ravi"))
    assert verdict.decision is Decision.CONFIRM


def test_install_needs_confirmation():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.TYPE, text="install this program"))
    assert verdict.decision is Decision.CONFIRM


def test_open_app_needs_confirmation():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.OPEN_APP, app="notepad"))
    assert verdict.decision is Decision.CONFIRM


def test_sensitive_app_needs_confirmation_for_clicks():
    gate = SafetyGate()
    verdict = gate.decide(
        Action(type=ActionType.CLICK, x=10, y=10), app_name="1Password"
    )
    assert verdict.decision is Decision.CONFIRM


def test_sensitive_app_allows_screenshot():
    gate = SafetyGate()
    verdict = gate.decide(Action(type=ActionType.SCREENSHOT), app_name="1Password")
    assert verdict.decision is Decision.ALLOW


def test_blocked_action_cannot_be_auto_approved():
    # Even with auto_approve on, BLOCK stays BLOCK — the gate never
    # lets a tier-1 rule be relaxed.
    gate = SafetyGate(auto_approve=True)
    verdict = gate.decide(Action(type=ActionType.TYPE, text="rm -rf /"))
    assert verdict.decision is Decision.BLOCK


def test_check_all_classifies_a_batch_in_order():
    gate = SafetyGate()
    verdicts = gate.check_all([
        Action(type=ActionType.CLICK, x=1, y=1),
        Action(type=ActionType.TYPE, text="delete everything"),
        Action(type=ActionType.TYPE, text="format d:"),
    ])
    assert [v.decision for v in verdicts] == [
        Decision.ALLOW, Decision.CONFIRM, Decision.BLOCK,
    ]
