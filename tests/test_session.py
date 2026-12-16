"""Tests for the agent loop (mock planner + null capture/executor).

These run the whole loop on Linux with no model, no display and no
real input — that is the point: the loop logic must be provable without
Windows.
"""

import tempfile

from divewind.capture import NullCapture
from divewind.executor import NullExecutor
from divewind.interrupt import InterruptFlag
from divewind.logging_setup import RunLogger
from divewind.planner import MockPlanner
from divewind.safety import SafetyGate
from divewind.session import AgentSession


def _session(instruction, **overrides):
    tmp = tempfile.mkdtemp()  # kept alive: the caller inspects the log path
    logger = RunLogger(tmp)
    session = AgentSession(
        instruction=instruction,
        planner=MockPlanner(),
        capture=NullCapture(),
        executor=NullExecutor(),
        gate=SafetyGate(),
        logger=logger,
        interrupt=InterruptFlag(),
        max_steps=overrides.get("max_steps", 5),
        approve=overrides.get("approve"),
    )
    result = session.run()
    calls = session.executor.calls
    return result, calls, logger


def test_mock_notepad_task_finishes():
    result, calls, _ = _session("open notepad")
    assert result.finished is True
    assert result.stopped_reason == "done"
    # open_app needs confirmation; the session asks via approve=None ->
    # console input, which is not available in tests, so it is denied.
    # The mock planner still finishes on the next round.
    assert result.steps >= 1


def test_click_task_executes_a_click():
    result, calls, _ = _session("click the button")
    assert result.finished is True
    assert any(c.type.value == "click" for c in calls)


def test_unknown_task_ends_with_done():
    result, _, _ = _session("do something vague")
    assert result.finished is True


def test_step_budget_stops_the_run():
    # A planner that never says done: use a MockPlanner subclass.
    from divewind.planner import Planner
    from divewind.actions import Action, ActionType

    class NeverDone(Planner):
        @property
        def name(self):
            return "never-done"

        def plan(self, instruction, frames):
            return [Action(type=ActionType.NOOP)]

    with tempfile.TemporaryDirectory() as tmp:
        session = AgentSession(
            instruction="loop forever",
            planner=NeverDone(),
            capture=NullCapture(),
            executor=NullExecutor(),
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=InterruptFlag(),
            max_steps=3,
        )
        result = session.run()
    assert result.finished is False
    assert result.stopped_reason == "budget_exhausted"
    assert result.steps == 3


def test_blocked_actions_never_reach_the_executor():
    from divewind.planner import Planner
    from divewind.actions import Action, ActionType

    class EvilPlanner(Planner):
        @property
        def name(self):
            return "evil"

        def plan(self, instruction, frames):
            return [
                Action(type=ActionType.TYPE, text="format c:"),
                Action(type=ActionType.DONE),
            ]

    with tempfile.TemporaryDirectory() as tmp:
        executor = NullExecutor()
        session = AgentSession(
            instruction="wipe the disk",
            planner=EvilPlanner(),
            capture=NullCapture(),
            executor=executor,
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=InterruptFlag(),
            max_steps=3,
        )
        result = session.run()
    assert result.actions_blocked == 1
    assert result.actions_executed == 0
    assert executor.calls == []


def test_interrupted_session_stops_cleanly():
    flag = InterruptFlag()
    flag.request("test interrupt")
    with tempfile.TemporaryDirectory() as tmp:
        session = AgentSession(
            instruction="open notepad",
            planner=MockPlanner(),
            capture=NullCapture(),
            executor=NullExecutor(),
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=flag,
            max_steps=5,
        )
        result = session.run()
    assert result.finished is False
    assert "interrupted" in result.stopped_reason


def test_run_log_is_written():
    _, _, logger = _session("click the button")
    assert logger.path is not None
    assert logger.path.exists()
    assert logger.events > 0
