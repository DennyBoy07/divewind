"""Tests for streaming execution (actions run as they arrive)."""

import tempfile

from divewind.actions import Action, ActionType
from divewind.capture import NullCapture
from divewind.executor import NullExecutor
from divewind.interrupt import InterruptFlag
from divewind.logging_setup import RunLogger
from divewind.planner import MockPlanner, Planner
from divewind.safety import SafetyGate
from divewind.session import AgentSession


class ScriptedStreamPlanner(Planner):
    """Yields DSL-style actions one by one, like a streaming model."""

    def __init__(self, lines):
        self._lines = lines

    @property
    def name(self):
        return "scripted-stream"

    def plan(self, instruction, frames):
        return list(self.plan_stream(instruction, frames))

    def plan_stream(self, instruction, frames):
        from divewind.dsl import parse_command_line

        for line in self._lines:
            yield parse_command_line(line)


def test_plan_stream_default_yields_plan_actions():
    planner = MockPlanner()
    actions = list(planner.plan_stream("click the button", []))
    assert [a.type for a in actions] == [ActionType.CLICK, ActionType.DONE]


def test_streaming_session_executes_actions_as_they_arrive():
    planner = ScriptedStreamPlanner(["click 100,100", "type hello", "done"])
    with tempfile.TemporaryDirectory() as tmp:
        executor = NullExecutor()
        session = AgentSession(
            instruction="do it",
            planner=planner,
            capture=NullCapture(),
            executor=executor,
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=InterruptFlag(),
            max_steps=5,
            streaming=True,
        )
        result = session.run()
    assert result.finished is True
    assert [a.type for a in executor.calls] == [
        ActionType.CLICK, ActionType.TYPE,
    ]


def test_streaming_session_stops_on_blocked_action_but_continues():
    planner = ScriptedStreamPlanner(["type format c:", "click 10,10", "done"])
    with tempfile.TemporaryDirectory() as tmp:
        executor = NullExecutor()
        session = AgentSession(
            instruction="wipe it",
            planner=planner,
            capture=NullCapture(),
            executor=executor,
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=InterruptFlag(),
            max_steps=5,
            streaming=True,
        )
        result = session.run()
    assert result.finished is True
    assert result.actions_blocked == 1
    assert [a.type for a in executor.calls] == [ActionType.CLICK]


def test_streaming_planner_error_mid_stream_stops_run():
    class BrokenStream(Planner):
        @property
        def name(self):
            return "broken-stream"

        def plan(self, instruction, frames):
            return [Action(type=ActionType.NOOP)]

        def plan_stream(self, instruction, frames):
            yield Action(type=ActionType.CLICK, x=1, y=1)
            raise RuntimeError("stream cut off")

    with tempfile.TemporaryDirectory() as tmp:
        session = AgentSession(
            instruction="do it",
            planner=BrokenStream(),
            capture=NullCapture(),
            executor=NullExecutor(),
            gate=SafetyGate(),
            logger=RunLogger(tmp),
            interrupt=InterruptFlag(),
            max_steps=5,
            streaming=True,
        )
        result = session.run()
    assert result.finished is False
    assert "planner_error" in result.stopped_reason
    assert result.actions_executed == 1  # the click ran before the cut
