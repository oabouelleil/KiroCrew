"""A follow-up whose recorded harness cannot start now is refused, never moved.

A sub-agent's conversation stays on one harness, the one ``SubagentInfo.backend`` names.
When a policy denies that harness, its program is gone, or it was installed after the
gateway started, a continuation and a retry are refused with the spawn endpoint's codes
and start nothing: not on that harness, and not on another one. A run the selection gate
moved before it started is followed up where it ran.

Drives the real endpoints, ``spawn``, ``continue_conversation_async``, the queued
follow-up and the selection gate. Only the session manager, its provider and what is
installed on this machine are doubled.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import subagent_continuable_helpers
from subagent_continuable_helpers import _manager, _mock_sessions, _stop_reason

from kiro_crew.agent_sdk import backend_install, backends
from kiro_crew.agent_sdk.backend_install import (
    INSTALLED,
    MISSING,
    UNKNOWN,
    BackendInstallState,
)
from kiro_crew.agent_sdk.drivers.acp import provider_label_for_backend
from kiro_crew.platform.context import current_context
from kiro_crew.testing.wait import await_until

pytestmark = pytest.mark.usefixtures("healthy_host_memory")
_close_subagent_managers = subagent_continuable_helpers._close_subagent_managers


@pytest.fixture(autouse=True)
def installs(monkeypatch):
    """This machine's harnesses: KAS, Claude and Pi, all allowed and installed."""
    states = {name: BackendInstallState(name, name, INSTALLED) for name in ("kas", "claude", "pi")}
    monkeypatch.setattr(backends, "_baseline", set(states))
    monkeypatch.setattr(backends, "_selectable", set(states))
    monkeypatch.setattr(backend_install, "probe_backend", lambda backend: states[backend])
    return states


def _deny(_installs: dict) -> None:
    backends.apply_selectable_denials({"pi"})


def _uninstall(installs: dict) -> None:
    installs["pi"] = BackendInstallState(
        "pi", "pi", MISSING, ("pi-acp",), install_command="npm i -g pi-acp"
    )


def _install_late(installs: dict) -> None:
    installs["pi"] = BackendInstallState("pi", "pi", INSTALLED, restart_required=True)


#: Why Pi cannot start now, the code that says so, and the way out its text names.
_LOST = pytest.mark.parametrize(
    "lose, code, way_out",
    [
        pytest.param(
            _deny,
            "unknown_backend",
            "policy to allow it, restart the gateway, then continue this run.",
            id="denied by policy",
        ),
        pytest.param(
            _uninstall,
            "backend_not_installed",
            "Install it (npm i -g pi-acp), then try again.",
            id="uninstalled",
        ),
        pytest.param(
            _install_late,
            "backend_restart_required",
            "Restart the gateway, then continue this run.",
            id="installed late",
        ),
    ],
)

#: What a policy denied while a run on Pi was queued, the build, and where the gate put it.
_MOVED = pytest.mark.parametrize(
    "denied, edition, ran_on",
    [
        pytest.param({"pi"}, "oss", "kas", id="Pi denied"),
        pytest.param({"pi", "kas"}, "oss", "claude", id="Pi and KAS denied"),
        pytest.param({"pi", "claude", "kas"}, "lts", "kas", id="an LTS build, all denied"),
    ],
)


class _Runs:
    """A real manager whose sessions are on the harness the selection gate gives them."""

    def __init__(self) -> None:
        from kiro_crew.members import select_provider_backend

        self.started_on: list[str] = []
        self.before_start = lambda: None
        sessions = _mock_sessions()
        provider, is_new, _resumed = sessions.get_or_create.return_value

        async def start(*_args: Any, **kwargs: Any) -> Any:
            self.before_start()
            backend = select_provider_backend(
                "subagent:x", "", "kas", backend_override=kwargs.get("backend_override")
            )
            self.started_on.append(backend)
            # A session is found again only on the harness it was made on.
            return provider, is_new, backend == self.started_on[0]

        sessions.get_or_create = AsyncMock(side_effect=start)
        self.sessions = sessions
        self.manager = self.restart()

    def restart(self) -> Any:
        """A new gateway on the same data home: no run is in memory."""
        self.manager = _manager(self.sessions)
        self.manager._spawn_stagger_secs = 0
        self.manager._provider_label_of = lambda _provider: provider_label_for_backend(
            self.started_on[-1]
        )
        return self.manager

    async def finished(self, backend: str | None = "pi", **fields: Any) -> Any:
        run = self.manager.spawn("first task", keep=True, backend=backend, **fields)
        assert run is not None and not run.error, _stop_reason(run)
        await self.settle()
        return run

    async def moved(self, denied: set[str]) -> Any:
        """A run on Pi that a policy denied while it was queued, so the gate moved it."""
        self.before_start = lambda: backends.apply_selectable_denials(denied)
        run = await self.finished()
        self.before_start = lambda: None
        assert run.backend == "pi" and self.started_on != ["pi"]
        return run

    async def settle(self) -> None:
        tasks = list(self.manager._tasks.values())
        await await_until(asyncio.gather(*tasks, return_exceptions=True), what="every run ended")

    async def post(self, action: str, run_id: str) -> tuple[int, dict]:
        """POST ``/api/spawn/{run_id}/{action}``, then let whatever it started end."""
        from kiro_crew.dashboard.handlers import messaging

        request = MagicMock()
        request.app = {
            "state": SimpleNamespace(subagents=self.manager, conversation_log=MagicMock())
        }
        request.headers = {}
        request.match_info = {"agent_id": run_id}
        request.json = AsyncMock(return_value={"task": "next task"})
        response = await getattr(messaging, f"api_spawn_{action}")(request)
        await self.settle()
        return response.status, json.loads(response.text)


@pytest.fixture
def runs():
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        yield _Runs()


def _assert_refused(status: int, body: dict, code: str, way_out: str) -> None:
    assert (status, body["code"]) == (400, code), body
    # The harness, the way out, and the backends a new run can start on.
    assert body["error"].startswith(f"{code}: this run's harness, Pi, ")
    assert way_out in body["error"]
    assert body["error"].endswith("a backend that can start: claude, kas.")


@pytest.mark.asyncio
@pytest.mark.parametrize("restarted", [False, True], ids=["in memory", "after a restart"])
@_LOST
async def test_a_continuation_is_refused(runs, installs, lose, code, way_out, restarted):
    run = await runs.finished()
    if restarted:
        runs.restart()
    lose(installs)
    known = set(runs.manager._agents)
    status, body = await runs.post("continue", run.id)
    assert runs.started_on == ["pi"], f"the follow-up started a session on {runs.started_on[1:]}"
    _assert_refused(status, body, code, way_out)
    assert set(runs.manager._agents) == known


@pytest.mark.asyncio
@pytest.mark.parametrize("follow_up", [False, True], ids=["a first run", "a follow-up"])
@_LOST
async def test_a_retry_is_refused_and_its_way_out_works(
    runs, installs, lose, code, way_out, follow_up
):
    run = await runs.finished()
    if follow_up:
        run = await runs.manager.continue_conversation_async(run.id, "second task")
        await runs.settle()
    run.error = "turn_limit:3"
    before = list(runs.started_on)
    working = dict(installs)
    lose(installs)
    status, body = await runs.post("retry", run.id)
    assert runs.started_on == before, f"the retry started on {runs.started_on[len(before):]}"
    _assert_refused(status, body, code, way_out)

    installs.update(working)
    backends.apply_selectable_denials(set())
    action = "retry"
    if "continue this run" in way_out:
        # A policy is read when a gateway starts, and that gateway has no record to retry.
        runs.restart()
        action = "continue"
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == [*before, "pi"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action, restarted",
    [("continue", False), ("continue", True), ("retry", False)],
    ids=["continued in memory", "continued after a restart", "retried"],
)
@_MOVED
async def test_a_run_moved_before_it_started_is_followed_up_where_it_ran(
    runs, monkeypatch, denied, edition, ran_on, action, restarted
):
    current_context()  # Composed before the edition is set: an LTS build's own needs a boot.
    monkeypatch.setattr("kiro_crew.edition.EDITION", edition)
    run = await runs.moved(denied)
    assert runs.started_on == [ran_on]
    run.error = "turn_limit:3"
    if restarted:
        runs.restart()
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == [ran_on, ran_on]
    assert not runs.manager.get(body["id"]).error


@pytest.mark.asyncio
@_MOVED
async def test_a_moved_run_that_never_got_a_session_is_retried_where_the_gate_put_it(
    runs, monkeypatch, denied, edition, ran_on
):
    """Its first start failed, so no harness holds a conversation of it."""
    current_context()  # Composed before the edition is set: an LTS build's own needs a boot.
    monkeypatch.setattr("kiro_crew.edition.EDITION", edition)

    def fail_to_start() -> None:
        backends.apply_selectable_denials(denied)
        raise RuntimeError("no session at this moment")

    runs.before_start = fail_to_start
    run = runs.manager.spawn("first task", keep=True, backend="pi")
    await runs.settle()
    assert run.outcome == "failed" and "no session at this moment" in run.error
    runs.before_start = lambda: None
    status, body = await runs.post("retry", run.id)
    assert status == 200, body
    assert runs.started_on == [ran_on]
    assert not runs.manager.get(body["id"]).error


@pytest.mark.asyncio
@pytest.mark.parametrize("restarted", [False, True], ids=["in memory", "after a restart"])
async def test_a_moved_run_is_refused_once_it_cannot_start_where_it_ran(runs, installs, restarted):
    run = await runs.moved({"pi"})
    if restarted:
        runs.restart()
    installs["kas"] = BackendInstallState("kas", "kas", MISSING, ("the KAS engine",))
    status, body = await runs.post("continue", run.id)
    assert (status, body["code"]) == (400, "backend_not_installed"), body
    assert "harness, Kiro Agent, is not installed on this machine" in body["error"]
    # Denied as well: the gate would start Claude now, where the session is not.
    backends.apply_selectable_denials({"pi", "kas"})
    status, body = await runs.post("continue", run.id)
    assert (status, body["code"]) == (400, "unknown_backend"), body
    assert runs.started_on == ["kas"]


@pytest.mark.asyncio
async def test_a_follow_up_moved_away_from_its_conversation_is_not_retried_there(runs, installs):
    """It got a session on KAS, and failed, but its conversation is on Pi."""
    run = await runs.finished()
    runs.before_start = lambda: _deny(installs)
    follow_up = await runs.manager.continue_conversation_async(run.id, "second task")
    await runs.settle()
    assert "resume_failed: " in follow_up.error
    status, body = await runs.post("retry", follow_up.id)
    assert runs.started_on == ["pi", "kas"]
    _assert_refused(status, body, "unknown_backend", "restart the gateway")


@pytest.mark.asyncio
async def test_a_queued_follow_up_tells_the_parent_why_it_did_not_run(runs, installs):
    announced: list[Any] = []
    runs.manager._on_done = AsyncMock(side_effect=announced.append)
    run = runs.manager.spawn("first task", keep=True, backend="pi")
    assert await runs.manager.follow_up_run(run.id, "one more thing") == (True, "queued")
    watcher = runs.manager._followup_watchers[run.id]
    _uninstall(installs)
    await runs.settle()
    await await_until(watcher, what="the queued follow-up was settled")
    assert runs.started_on == ["pi"]
    assert announced[-1].id != run.id
    assert announced[-1].error.startswith("backend_not_installed: ")


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_the_failover_list_does_not_move_a_follow_up(runs, installs, monkeypatch, action):
    """``agent.acp_failover`` picks where a NEW run starts; a conversation cannot move."""
    from kiro_crew import acp_failover_chain

    monkeypatch.setattr(
        acp_failover_chain,
        "_failover_block",
        lambda: {"enabled": True, "chain": ["pi", "claude"]},
    )
    run = await runs.finished()
    run.error = "turn_limit:3"
    _uninstall(installs)
    status, body = await runs.post(action, run.id)
    assert runs.started_on == ["pi"]
    _assert_refused(status, body, "backend_not_installed", "npm i -g pi-acp")


@pytest.mark.asyncio
@pytest.mark.parametrize("installed", [INSTALLED, UNKNOWN])
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_a_harness_that_can_start_runs_the_follow_up(runs, installs, action, installed):
    """An undecided probe does not block, as it does not block a new run."""
    run = await runs.finished()
    run.error = "turn_limit:3"
    installs["pi"] = BackendInstallState("pi", "pi", installed)
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == ["pi", "pi"]


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_a_run_that_named_no_harness_is_not_checked(runs, monkeypatch, action):
    run = await runs.finished(backend=None)
    run.error = "turn_limit:3"
    probe = MagicMock(side_effect=AssertionError("probed for a run on the default harness"))
    monkeypatch.setattr(backend_install, "probe_backend", probe)
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == ["kas", "kas"]


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_a_required_run_keeps_its_own_refusal(runs, installs, action):
    """``required_harness`` refuses it at its cold start and names no harness to its app."""
    from kiro_crew.required_harness import REFUSAL_CODES

    run = await runs.finished()
    run.error, run.require = "turn_limit:3", ("tools_allowlist",)
    _uninstall(installs)
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == ["pi"]
    refusal = runs.manager.get(body["id"]).error
    assert any(code in refusal for code in REFUSAL_CODES) and "Pi" not in refusal


def test_an_unknown_recorded_value_is_refused_and_never_repeated():
    from kiro_crew.recorded_harness import recorded_harness_refusal

    code, error = recorded_harness_refusal("not-a-harness", "no-such-run", None)
    assert code == "unknown_backend"
    assert "an unknown harness" in error and "not-a-harness" not in error


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_claude_code_without_the_claude_program_still_runs(runs, installs, action):
    """The adapter can carry its own ``claude``, so its start decides."""
    run = await runs.finished(backend="claude")
    run.error = "turn_limit:3"
    installs["claude"] = BackendInstallState("claude", "claude", MISSING, ("claude",))
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == ["claude", "claude"]


def test_missing_parts_with_no_install_step_are_named(installs):
    from kiro_crew.recorded_harness import recorded_harness_refusal

    parts = ("claude-agent-acp", "claude")
    installs["claude"] = BackendInstallState("claude", "claude", MISSING, parts)
    code, error = recorded_harness_refusal("claude", "no-such-run", None)
    assert code == "backend_not_installed"
    assert "(missing: claude-agent-acp, claude). " in error
    assert " Install it, then try again. " in error


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["continue", "retry"])
async def test_a_run_recorded_on_kiro_follows_up_on_kas(runs, action):
    """The Kiro CLI harness is removed; a run recorded on it (``""``) reads as KAS."""
    run = await runs.finished(backend="")
    run.error = "turn_limit:3"
    status, body = await runs.post(action, run.id)
    assert status == 200, body
    assert runs.started_on == ["kas", "kas"]
