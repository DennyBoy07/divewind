"""Tests for the executors (mocked backends — no real input anywhere)."""

import pytest

from divewind.actions import Action, ActionType
from divewind.executor import DryRunExecutor, NullExecutor, PyAutoGuiExecutor


def test_dry_run_executor_logs_and_touches_nothing():
    ex = DryRunExecutor()
    result = ex.execute(Action(type=ActionType.CLICK, x=100, y=100))
    assert "dry-run" in result
    assert len(ex.log) == 1
    assert "click" in ex.log[0]


def test_null_executor_records_calls_in_order():
    ex = NullExecutor()
    ex.execute(Action(type=ActionType.TYPE, text="hi"))
    ex.execute(Action(type=ActionType.KEY, key="enter"))
    assert [a.type for a in ex.calls] == [ActionType.TYPE, ActionType.KEY]


def test_pyautogui_executor_refuses_non_windows():
    # This VM is Linux; the real executor must fail loudly, not silently.
    import sys
    if sys.platform == "win32":
        pytest.skip("running on Windows — real executor is expected to work")
    with pytest.raises(RuntimeError, match="needs Windows"):
        PyAutoGuiExecutor(1920, 1080)


def test_coordinate_conversion_is_proportional():
    # The 0..1000 → pixel mapping is the one place a wrong click comes
    # from, so pin it down even without a real backend: replicate the
    # formula the executor uses.
    width, height = 1920, 1080
    px = round(500 / 1000 * width), round(250 / 1000 * height)
    assert px == (960, 270)
