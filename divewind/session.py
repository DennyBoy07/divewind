"""The agent loop: capture → plan → gate → execute → verify, repeat.

One :class:`AgentSession` runs one user instruction to completion (or to
interruption, or to the step budget). It is the only place the loop
lives; planners, capture backends, executors and the safety gate are all
injected, so tests can run the whole loop with mocks on Linux.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .actions import Action, ActionType
from .capture import Frame, ScreenCapture
from .executor import Executor
from .interrupt import InterruptFlag
from .logging_setup import RunLogger
from .planner import Planner
from .safety import Decision, SafetyGate


@dataclass
class SessionResult:
    """What happened, in one place, for the CLI and the logs."""

    finished: bool            # True if the planner said done
    steps: int                # planner rounds executed
    actions_executed: int
    actions_blocked: int
    actions_needing_approval: int
    stopped_reason: str = ""  # done | interrupted | budget | planner_error | ...


class AgentSession:
    """Runs the capture → plan → gate → execute loop for one instruction."""

    def __init__(
        self,
        instruction: str,
        planner: Planner,
        capture: ScreenCapture,
        executor: Executor,
        gate: SafetyGate,
        logger: RunLogger,
        interrupt: InterruptFlag,
        max_steps: int = 25,
        approve: object = None,
        streaming: bool = False,
    ) -> None:
        self.instruction = instruction
        self.planner = planner
        self.capture = capture
        self.executor = executor
        self.gate = gate
        self.logger = logger
        self.interrupt = interrupt
        self.max_steps = max_steps
        # approve: callable(Action) -> bool, or None (console prompt).
        self.approve = approve
        # streaming: execute each planned action the moment it arrives
        # (line-DSL streaming), instead of waiting for the whole plan.
        self.streaming = streaming
        self._frames: list[Frame] = []

    def _ask_user(self, action: Action, reason: str) -> bool:
        """Ask for approval of a confirm-level action."""
        if self.approve is not None:
            return bool(self.approve(action))  # type: ignore[operator]
        try:
            answer = input(
                f"\nApproval needed for {action.to_dict()}\n"
                f"Reason: {reason}\nAllow? [y/N] "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt, OSError):
            # No readable stdin (tests, pipes, CI): deny safely.
            return False
        return answer in ("y", "yes")

    def run(self) -> SessionResult:
        self.logger.log(
            "session_start",
            instruction=self.instruction,
            planner=self.planner.name,
            executor=self.executor.name,
            max_steps=self.max_steps,
        )
        executed = blocked = need_approval = 0

        for step in range(1, self.max_steps + 1):
            if self.interrupt.is_set():
                return self._finish(False, step - 1, executed, blocked,
                                    need_approval, f"interrupted: {self.interrupt.reason}")
            clocks: dict[str, float] = {}
            t0 = time.monotonic()

            # 1. Observe.
            frame = self.capture.grab()
            self._frames.append(frame)
            clocks["observation"] = time.monotonic() - t0

            # 2. Plan (streaming: actions arrive one by one and are
            #    executed below the moment each line is complete).
            t0 = time.monotonic()
            try:
                if self.streaming:
                    action_iter = self.planner.plan_stream(self.instruction, [frame])
                else:
                    action_iter = iter(self.planner.plan(self.instruction, [frame]))
            except Exception as exc:  # planner errors stop the run, loudly
                self.logger.log("planner_error", step=step, error=str(exc))
                return self._finish(False, step - 1, executed, blocked,
                                    need_approval, f"planner_error: {exc}")
            clocks["inference"] = time.monotonic() - t0

            # 3. Gate + execute, one action at a time.
            t0 = time.monotonic()
            done = False
            try:
                for action in action_iter:
                    if self.interrupt.is_set():
                        break
                    verdict = self.gate.decide(action)
                    if verdict.decision is Decision.BLOCK:
                        blocked += 1
                        self.logger.log("action_blocked", step=step,
                                        action=action.to_dict(), reason=verdict.reason)
                        continue
                    if verdict.decision is Decision.CONFIRM:
                        need_approval += 1
                        if not self.gate.auto_approve and not self._ask_user(action, verdict.reason):
                            self.logger.log("action_denied", step=step,
                                            action=action.to_dict(), reason=verdict.reason)
                            continue
                    if action.type is ActionType.DONE:
                        done = True
                        break
                    if action.type is ActionType.ASK:
                        self.logger.log("action_ask", step=step, text=action.text)
                        print(f"\nDivewind asks: {action.text}")
                        return self._finish(False, step, executed, blocked,
                                            need_approval, "asked_user")
                    if action.type is ActionType.ANNOTATE:
                        # v1 logs annotations; the overlay that draws them
                        # is a later milestone.
                        executed += 1
                        self.logger.log("annotation", step=step, text=action.text)
                        continue
                    result = self.executor.execute(action)
                    executed += 1
                    self.logger.log("action_executed", step=step,
                                    action=action.to_dict(), result=result)
            except Exception as exc:  # streaming planner errors mid-round
                self.logger.log("planner_error", step=step, error=str(exc))
                return self._finish(False, step - 1, executed, blocked,
                                    need_approval, f"planner_error: {exc}")
            clocks["dispatch"] = time.monotonic() - t0

            # 4. Verify: a fresh frame is captured at the top of the next
            #    round, so the planner sees the result of its actions.
            self.logger.log_step(step, clocks, executed=executed, done=done)
            if done:
                return self._finish(True, step, executed, blocked,
                                    need_approval, "done")

        return self._finish(False, self.max_steps, executed, blocked,
                            need_approval, "budget_exhausted")

    def _finish(self, finished: bool, steps: int, executed: int, blocked: int,
                need_approval: int, reason: str) -> SessionResult:
        self.logger.log(
            "session_end", finished=finished, steps=steps,
            actions_executed=executed, actions_blocked=blocked,
            actions_needing_approval=need_approval, reason=reason,
        )
        return SessionResult(
            finished=finished, steps=steps, actions_executed=executed,
            actions_blocked=blocked, actions_needing_approval=need_approval,
            stopped_reason=reason,
        )
