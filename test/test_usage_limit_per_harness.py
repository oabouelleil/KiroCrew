"""A usage limit on one harness pauses only the work that harness would run.

Spec: ``docs/system-specs/common/error-handling.md``, "Usage limit mid-turn". The other
rules of the pause are pinned in ``test_usage_limit_pause.py``. Pinned here, on one manual
clock:

* background passes, waiting steps and scheduled jobs wait for their own harness's limit
  and for no other one;
* Kiro CLI and Kiro Agent spend one Kiro plan, so they wait together;
* a limit whose harness is not known pauses every harness, as before;
* waits and holds saved before the split still count, and an older version reads the new
  ones;
* what a person reads names the harness that is paused.
"""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from overload_fakes import Clock, open_task_store
from test_consolidation_fresh_conversation import _consolidator, _real_manager, _requests
from test_dependency_coordinator import _coord, _running
from usage_limit_fakes import kas_402_error

from kiro_crew import limit_reset, usage_limit_pause
from kiro_crew.acp.client import AcpError, _raise_acp_error
from kiro_crew.agent_sdk.capabilities import capabilities_for
from kiro_crew.agent_sdk.user_rate_limit_pause import user_rate_limit_pauses_background
from kiro_crew.cron import CronJob, CronSchedule, CronService
from kiro_crew.cron_service import model as cron_model
from kiro_crew.llm_helpers import background_turn, run_bg_oneliner, stream_and_collect
from kiro_crew.session import _BG_BLIND_RECYCLE_PROMPTS, BACKGROUND_KEY
from kiro_crew.taskq import model
from kiro_crew.taskq.adapters import acp_provider
from kiro_crew.taskq.adapters import http as adapter_clock
from kiro_crew.testing.clock import ManualClock
from kiro_crew.usage_limit_contract import UsageWindowReading
from kiro_crew.usage_limit_cron_hold import hold_for_usage_limit

#: Noon, UTC.
NOW = 1_798_200_000.0
HOUR = 3600.0
#: The Claude adapter's sentence for its 5-hour window: 18:00 UTC is six hours ahead.
CLAUDE_LIMIT = "Internal error: You've hit your session limit · resets 6pm (UTC)"
CLAUDE_RESET = NOW + 6 * HOUR
TWO_HOURS = "You've hit your usage limit. It resets in 2 hours."
KIRO_CLI, KIRO_AGENT = "", "kas"


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch):
    usage_limit_pause.reset_state()
    manual = ManualClock(start=NOW)
    manual.install(monkeypatch, usage_limit_pause)
    manual.install(monkeypatch, adapter_clock)
    manual.install(monkeypatch, cron_model)
    manual.install(monkeypatch, limit_reset, time=False, datetime=True)
    yield manual
    usage_limit_pause.reset_state()


def _limit(backend: str, message: str = "") -> AcpError:
    """The error a spent limit on *backend* raises, through the one raise path."""
    text = message or (CLAUDE_LIMIT if backend == "claude" else TWO_HOURS)
    with pytest.raises(AcpError) as excinfo:
        _raise_acp_error({"code": -32603, "message": text}, backend=backend)
    assert excinfo.value.usage_limit is True, "premise: a spent limit"
    return excinfo.value


def _unknown_limit() -> AcpError:
    """A spent limit that no harness is named on."""
    exc = AcpError(TWO_HOURS)
    exc.usage_limit, exc.usage_limit_reset_at = True, NOW + 2 * HOUR
    return exc


def _sessions(background: str | None, opened: Any = None) -> MagicMock:
    """A session manager whose default harness is *background*, with *opened* still open."""
    sessions = MagicMock()
    sessions._configured_bg_backend_raw = lambda: background
    sessions.get_provider = lambda _key: opened
    return sessions


#: Which limit pauses which harness's background work.
_PAUSES = [
    pytest.param("claude", "claude", True, id="claude-pauses-claude"),
    pytest.param("claude", "codex", False, id="claude-leaves-codex"),
    pytest.param("claude", KIRO_CLI, False, id="claude-leaves-kiro-cli"),
    pytest.param("claude", KIRO_AGENT, False, id="claude-leaves-kiro-agent"),
    pytest.param("codex", "claude", False, id="codex-leaves-claude"),
    pytest.param("codex", "codex", True, id="codex-pauses-codex"),
    pytest.param(KIRO_AGENT, KIRO_CLI, True, id="kiro-agent-pauses-kiro-cli"),
    pytest.param(KIRO_CLI, KIRO_AGENT, True, id="kiro-cli-pauses-kiro-agent"),
    pytest.param(KIRO_AGENT, "codex", False, id="kiro-agent-leaves-codex"),
    pytest.param(None, KIRO_CLI, True, id="unknown-pauses-kiro-cli"),
    pytest.param(None, "claude", True, id="unknown-pauses-claude"),
]


def _met(backend: str | None) -> AcpError:
    """A run on *backend* met its limit, as every waiting step and sub-agent reports it."""
    exc = _unknown_limit() if backend is None else _limit(backend)
    assert acp_provider.classify(exc) is not None
    return exc


class TestBackgroundPasses:
    @pytest.mark.parametrize("limited, background, waits", _PAUSES)
    def test_titles_tips_and_suggestions(self, limited, background, waits):
        """On Kiro they wait for Kiro's limit alone; on another harness they never waited."""
        sessions = _sessions(background)
        assert user_rate_limit_pauses_background(sessions) is False
        _met(limited)
        on_kiro = background in (KIRO_CLI, KIRO_AGENT)
        assert user_rate_limit_pauses_background(sessions) is (waits and on_kiro)

    def test_the_wait_ends_at_the_reset(self, clock):
        _met(KIRO_AGENT)
        clock.advance(2 * HOUR - 1)
        assert user_rate_limit_pauses_background(_sessions(KIRO_CLI)) is True
        clock.advance(1)
        assert user_rate_limit_pauses_background(_sessions(KIRO_CLI)) is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize("limited, background, waits", _PAUSES)
    async def test_memory_clean_up(self, monkeypatch, limited, background, waits):
        from kiro_crew import history_consolidation
        from kiro_crew import history_consolidation_pass as consolidation
        from kiro_crew.history_consolidation_span import _ConsolidationNotDispatched

        started: list[str] = []

        def background_turn(_sessions: Any, *, task: str, **_kw: Any) -> Any:
            started.append(task)
            raise RuntimeError("far enough")

        monkeypatch.setattr(history_consolidation, "background_turn", background_turn)
        consolidator = MagicMock(_shared_session_lock=None, _shared_session_wait_until=0.0)
        consolidator._shared_session_wait_secs = 0.0
        consolidator._sessions = _sessions(background)
        _met(limited)
        with pytest.raises(_ConsolidationNotDispatched) as refused:
            await consolidation._call_llm(consolidator, "prompt")
        assert started == ([] if waits else ["consolidation"])
        assert ("usage limit" in str(refused.value)) is waits

    def test_an_unreadable_background_harness_waits_for_every_limit(self):
        _met("claude")
        assert usage_limit_pause.hold_in_force(backend=None) is True

    def test_a_later_limit_on_another_harness_moves_no_ones_reset(self):
        _met("claude")
        _met("codex")
        assert usage_limit_pause.hold_until(backend="claude") == CLAUDE_RESET
        assert usage_limit_pause.hold_until(backend="codex") == NOW + 2 * HOUR
        assert usage_limit_pause.hold_until(backend="kas") is None
        # A reader with no harness waits for the latest of them, as before the split.
        assert usage_limit_pause.hold_until() == CLAUDE_RESET


async def _clean_up(sessions: Any, prompt: str) -> str:
    """One memory clean-up job on *sessions*: why it waited, or ``""`` when it was sent."""
    from kiro_crew import history_consolidation_pass as consolidation
    from kiro_crew.history_consolidation_span import (
        _ConsolidationNotDispatched,
        _ConsolidationReplyUnusable,
    )

    try:
        await consolidation._call_llm(_consolidator(sessions), prompt)
    except _ConsolidationNotDispatched as refused:
        return str(refused)
    except _ConsolidationReplyUnusable:  # the stand-in answers in prose
        return ""
    raise AssertionError("the stand-in never answers in JSON")


async def _move_default(sessions: Any, backend: str) -> None:
    """Settings moved the default harness; open sessions stay."""
    cfg = copy.deepcopy(sessions._cfg)
    cfg.agent.acp_backend, cfg.session.pool_size = backend, 0
    await sessions.refresh_defaults(cfg)
    assert sessions._configured_bg_backend_raw() == backend


@pytest.mark.usefixtures("ample_host_free_memory")
class TestOpenSessionAfterTheDefaultMoved:
    """A background session keeps the harness it started on when the default moves.

    A real session manager; the repo's stand-in plays Claude Code and Kiro Agent.
    """

    @pytest.fixture(autouse=True)
    def stand_in(self, monkeypatch):
        from kiro_crew.acp.client_claude import ClaudeAcpClient
        from kiro_crew.testing import fake_acp_backend

        monkeypatch.setenv("CLAUDE_AGENT_ACP_BIN", fake_acp_backend.__file__)
        # It names no adapter version, and a session without tools asks for a recent one.
        monkeypatch.setattr(
            ClaudeAcpClient, "_claude_adapter_below_setting_sources_floor", lambda _self: False
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("limited, waits", [("claude", True), (KIRO_AGENT, False)])
    async def test_memory_clean_up(self, tmp_path, monkeypatch, limited, waits):
        sessions, store = _real_manager(tmp_path, monkeypatch)
        try:
            await _move_default(sessions, "claude")
            assert await _clean_up(sessions, "JOB-ONE") == ""
            await _move_default(sessions, KIRO_AGENT)
            _met(limited)
            refused = await _clean_up(sessions, "JOB-TWO")
        finally:
            await sessions.close_all()
        assert refused == ("usage limit spent until its reset" if waits else "")
        requests = _requests(store)
        assert len(requests) == (1 if waits else 2)
        assert len({request["process"] for request in requests}) == 1, "one open session"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("limited, waits", [(KIRO_AGENT, False), ("claude", True)])
    async def test_a_session_whose_process_ended_starts_again_on_the_new_default(
        self, monkeypatch, limited, waits
    ):
        from kiro_crew import history_consolidation

        ended = SimpleNamespace(
            capabilities=capabilities_for(KIRO_AGENT), is_process_alive=lambda: False
        )
        turn = MagicMock(side_effect=RuntimeError("far enough"))
        monkeypatch.setattr(history_consolidation, "background_turn", turn)
        _met(limited)
        refused = await _clean_up(_sessions("claude", ended), "JOB")
        assert ("usage limit" in refused) is waits and turn.called is not waits

    @pytest.mark.asyncio
    async def test_titles_tips_and_suggestions(self, tmp_path, monkeypatch):
        """They go by the new default: a refusal on the open session counts towards its
        restart there, and a wait would not."""
        spent = {"when": "TITLE", "error": {"code": -32603, "message": TWO_HOURS}}
        script = tmp_path / "kiro-is-spent.json"
        script.write_text(json.dumps({"replies": [spent]}))
        sessions, _store = _real_manager(tmp_path, monkeypatch)
        try:
            monkeypatch.setenv("KIROCREW_FAKE_ACP_SCRIPT", str(script))
            async with background_turn(sessions, task="lesson") as client:
                await stream_and_collect(client, "LESSON")
            monkeypatch.delenv("KIROCREW_FAKE_ACP_SCRIPT")  # Claude has usage left
            await _move_default(sessions, "claude")
            _met(KIRO_AGENT)
            sessions._sessions[BACKGROUND_KEY].prompt_count = _BG_BLIND_RECYCLE_PROMPTS - 1
            assert user_rate_limit_pauses_background(sessions) is False
            with pytest.raises(AcpError) as refused:
                await run_bg_oneliner(sessions, "TITLE-ONE")
            assert refused.value.usage_limit is True, "premise: sent to the open session"
            assert user_rate_limit_pauses_background(sessions) is False
            assert await run_bg_oneliner(sessions, "TITLE-TWO")
            assert sessions.get_provider(BACKGROUND_KEY).capabilities.backend == "claude"
        finally:
            await sessions.close_all()


class TestAccountChange:
    def test_a_new_kiro_account_ends_kiros_hold_and_no_other_one(self):
        _met("claude")
        _met(KIRO_AGENT)
        usage_limit_pause.forget_account()
        assert usage_limit_pause.hold_until(backend=KIRO_AGENT) is None
        assert usage_limit_pause.hold_until(backend="claude") == CLAUDE_RESET

    def test_it_ends_a_hold_that_named_no_harness(self):
        _met(None)
        usage_limit_pause.forget_account()
        assert usage_limit_pause.hold_until() is None

    def test_kiros_usage_reading_holds_kiro_alone(self):
        _raise_402 = kas_402_error()
        with pytest.raises(AcpError):
            _raise_acp_error(_raise_402, backend=KIRO_AGENT)
        usage_limit_pause.note_usage_windows([UsageWindowReading("5-hour", 100.0, NOW + HOUR)])
        assert usage_limit_pause.hold_until(backend=KIRO_CLI) == NOW + HOUR
        assert usage_limit_pause.hold_until(backend="claude") is None


class TestWaitingSteps:
    """Sub-agents, Task Runner steps and workflow calls: one wait line per plan."""

    def test_each_plan_has_its_own_line(self):
        scopes = {b: acp_provider.classify(_limit(b)).dependency_scope for b in ("claude", "codex")}
        assert scopes["claude"] != scopes["codex"]
        kiro = {acp_provider.classify(_limit(b)).dependency_scope for b in (KIRO_CLI, KIRO_AGENT)}
        assert len(kiro) == 1 and not kiro & set(scopes.values())

    def test_a_limit_with_no_harness_keeps_the_line_every_version_reads(self):
        assert acp_provider.classify(_unknown_limit()).dependency_scope == usage_limit_pause.SCOPE

    def test_a_step_wakes_at_its_own_reset(self, tmp_path):
        """Claude's reset is four hours after Codex's: the Codex step does not wait for it."""
        ticks = Clock(NOW)
        opened = open_task_store(tmp_path, ticks, name="tasks/tasks.db", window=64)
        store = next(opened)
        try:
            woken: list[str] = []
            coordinator = _coord(store, ticks, on_wake=woken.append)
            for step in ("codex", "claude"):
                signal = acp_provider.classify(_limit(step))
                coordinator.report(step, signal, generation=_running(store, step))
            ticks.advance(2 * HOUR + 60)
            coordinator.tick()
            assert woken == ["codex"]
            assert store.state_of("claude") == model.WAITING_DEPENDENCY
        finally:
            opened.close()

    def test_a_wait_saved_before_the_split_is_still_kept_and_woken(self, tmp_path):
        """And the other way round: the line is only a name, so an older version that finds
        a new one waits on it and wakes it the same way."""
        ticks = Clock(NOW)
        opened = open_task_store(tmp_path, ticks, name="tasks/tasks.db", window=64)
        store = next(opened)
        try:
            lines = {
                "before the split": acp_provider.classify(_unknown_limit()),
                "after it": acp_provider.classify(_limit("codex")),
            }
            first = _coord(store, ticks)
            for step, signal in lines.items():
                first.report(step, signal, generation=_running(store, step))
            woken: list[str] = []
            restarted = _coord(store, ticks, on_wake=woken.append)
            assert restarted.rebuild() == 2
            ticks.advance(2 * HOUR - 60)
            restarted.tick()
            assert woken == []
            ticks.advance(120)
            restarted.tick()
            assert sorted(woken) == sorted(lines)
        finally:
            opened.close()

    @pytest.mark.asyncio
    async def test_a_workflow_call_still_fails_at_once_when_its_run_ends_first(self, tmp_path):
        from kiro_crew.taskq.adapters.runner import RunnerAdmission, RunnerLane, workflow_task_id
        from kiro_crew.taskq.store import TaskStore
        from kiro_crew.workflows import agent_pool

        limit = _limit("claude")
        store = TaskStore(tmp_path / "tasks.db", network_fs=False).open()
        try:
            call = agent_pool.admitted_agent_fn(
                AsyncMock(side_effect=limit),
                RunnerAdmission(store, lane=RunnerLane(1)),
                run_id="wf",
                run_secs=HOUR,
            )
            with patch.object(agent_pool.time, "time", lambda: NOW):
                with pytest.raises(AcpError):
                    await call("p", {})
            assert store.state_of(workflow_task_id("wf", 1)) == model.FAILED
        finally:
            store.close()

    def test_the_reason_a_step_waits_names_the_harness(self):
        assert acp_provider.classify(_limit("claude")).detail.startswith("Claude Code: ")
        assert acp_provider.classify(_limit("codex")).detail.startswith("OpenAI Codex: ")
        assert acp_provider.classify(_limit(KIRO_AGENT)).detail.startswith("Kiro: ")
        assert acp_provider.classify(_unknown_limit()).detail == TWO_HOURS


def _job(job_id: str = "j", **kwargs: Any) -> CronJob:
    return CronJob(
        id=job_id,
        name=f"job {job_id}",
        message="m",
        schedule=CronSchedule(kind="every", every_secs=300),
        **kwargs,
    )


def _hold(job: CronJob, exc: AcpError, dashboard: Any) -> list[str]:
    """Hold *job* for *exc*; what its tab says."""
    with patch("kiro_crew.dashboard.cron_run_ending.inject_cron_run_ending_to_dashboard") as tab:
        assert hold_for_usage_limit(job, exc, dashboard) is not None
    return [call.args[2] for call in tab.call_args_list]


class TestScheduledJobs:
    def test_one_bell_per_harness_and_every_text_names_it(self):
        dashboard = MagicMock()
        for job, backend in (("a", "claude"), ("b", "claude"), ("c", "codex"), ("d", "claude")):
            [row] = _hold(_job(job), _limit(backend), dashboard)
            name = {"claude": "Claude Code", "codex": "OpenAI Codex"}[backend]
            assert row.startswith(f"Usage limit on {name} reached. The next run starts after ")
        bells = [call.args[1:3] for call in dashboard.notify.call_args_list]
        assert [title for title, _body in bells] == [
            "Claude Code jobs wait: usage limit",
            "OpenAI Codex jobs wait: usage limit",
        ]
        assert bells[0][1].startswith("Claude Code jobs run again after ")

    def test_a_limit_with_no_harness_keeps_the_plain_texts(self):
        dashboard = MagicMock()
        [row] = _hold(_job(), _unknown_limit(), dashboard)
        assert row.startswith("Usage limit reached. The next run starts after ")
        assert dashboard.notify.call_args.args[1] == "Scheduled jobs wait for your usage limit"
        assert dashboard.notify.call_args.args[2].startswith("Scheduled jobs run again after ")

    def test_a_job_that_moved_harness_waits_for_the_new_limit_only(self):
        """Run now on Codex, after Claude's limit held the job for four hours longer."""
        job = _job()
        _hold(job, _limit("claude"), None)
        assert cron_model.limit_hold_ends(job) == CLAUDE_RESET
        _hold(job, _limit("codex"), None)
        assert cron_model.limit_hold_ends(job) == NOW + 2 * HOUR
        # The same harness's earlier reset never shortens a wait.
        _hold(job, _limit("codex", "You've hit your usage limit. It resets in 1 hour."), None)
        assert cron_model.limit_hold_ends(job) == NOW + 2 * HOUR

    def test_a_limit_with_no_harness_never_shortens_a_wait(self):
        job = _job()
        _hold(job, _limit("claude"), None)
        _hold(job, _unknown_limit(), None)
        assert cron_model.limit_hold_ends(job) == CLAUDE_RESET

    def _reloaded(self, tmp_path, change) -> CronJob:
        service = CronService(base_dir=tmp_path)
        service._load()
        job_id = service.add_job(name="w", message="m", every_secs=600).id
        change(service.get_job(job_id))
        service._save()
        again = CronService(base_dir=tmp_path)
        again._load()
        return again.get_job(job_id)

    def test_the_harness_is_saved_with_the_hold_and_cleared_with_it(self, tmp_path):
        job = self._reloaded(tmp_path, lambda job: _hold(job, _limit("claude"), None))
        assert cron_model.limit_hold_ends(job) == CLAUDE_RESET
        assert usage_limit_pause.limit_label(job.limit_hold_plan) == "Claude Code"
        job.record_success()
        assert job.limit_hold_plan == "" and cron_model.limit_hold_ends(job) == 0.0

    def test_a_hold_saved_before_the_split_still_counts(self, tmp_path):
        def held_by_an_older_version(job: CronJob) -> None:
            job.limit_hold_until = CLAUDE_RESET

        job = self._reloaded(tmp_path, held_by_an_older_version)
        assert cron_model.limit_hold_ends(job) == CLAUDE_RESET
        assert usage_limit_pause.limit_label(job.limit_hold_plan) == ""
        # Which harness held it is not known, so another limit never shortens it.
        _hold(job, _limit("codex"), None)
        assert cron_model.limit_hold_ends(job) == CLAUDE_RESET

    def test_a_job_that_is_not_held_is_saved_as_before(self, tmp_path):
        self._reloaded(tmp_path, lambda job: None)
        [stored] = [p for p in tmp_path.rglob("crons.json")]
        [record] = json.loads(stored.read_text())["jobs"]
        assert "limit_hold_plan" not in record

    def test_the_job_list_an_agent_reads_names_the_harness(self, monkeypatch, clock):
        from kiro_crew import mcp_cron_list_render as job_list

        clock.install(monkeypatch, job_list)
        job = _job(last_run_ts=NOW)
        _hold(job, _limit("claude"), None)
        job.last_status, job.last_error_kind = "error", cron_model.USAGE_LIMIT_HELD_KIND
        full, short = job_list._render_cron_list_full([job]), job_list._render_cron_list_compact(
            [job]
        )
        assert "Waiting: the usage limit on Claude Code was reached" in full
        assert "last=waiting for the usage limit on Claude Code" in short


class TestChatCard:
    def test_the_row_names_the_harness_beside_the_reset(self):
        from kiro_crew.dashboard.chat_turn.recovery import _terminal_error_meta

        assert _terminal_error_meta(_limit("claude")) == {
            "kind": "usage_limit",
            "reset_at": "2026-12-25T18:00:00+00:00",
            "limit_harness": "Claude Code",
        }
        assert "limit_harness" not in _terminal_error_meta(_unknown_limit())
        assert usage_limit_pause.hold_until(backend="claude") == CLAUDE_RESET


class TestTerminalOutput:
    @pytest.mark.parametrize(
        "opened, default, turns",
        [
            pytest.param("codex", KIRO_AGENT, 1, id="neither"),
            pytest.param("claude", KIRO_AGENT, 0, id="the-open-session"),
            pytest.param(KIRO_AGENT, "claude", 0, id="the-default-that-moved"),
            pytest.param(None, KIRO_AGENT, 0, id="open-session-names-no-harness"),
            pytest.param("codex", None, 0, id="default-not-readable"),
        ],
    )
    def test_claude_is_spent_and_a_command_ends_in_a_chat_that_may_run_on(
        self, tmp_path, monkeypatch, opened, default, turns
    ):
        """The turn may close the open session and start on the default, so both count."""
        from test_terminal_run_wake import _run

        from kiro_crew.config.loader import KiroCrewConfig

        def load(_cls: Any, *_args: Any, **_kwargs: Any) -> KiroCrewConfig:
            if default is None:
                raise OSError("config.json cannot be read")
            config = KiroCrewConfig()
            config.agent.acp_backend = default
            return config

        async def scenario(chat: Any) -> None:
            monkeypatch.setattr(KiroCrewConfig, "load", classmethod(load))
            named = {} if opened is None else {"capabilities": capabilities_for(opened)}
            chat.state.sessions.get_provider = lambda _key: SimpleNamespace(**named)
            chat.state.sessions.is_provider_alive = AsyncMock(return_value=True)
            _met("claude")
            chat.ended("built in 3s")

        assert len(_run(tmp_path, monkeypatch, scenario).turns) == turns
