"""A chat that changes harness keeps its old session until the new harness answers.

No harness can load another one's session, so a chat that moves gets a fresh session on the
new harness, with the conversation replayed into it by its first turn. Until that session
answers, the old one is the only one that holds what the agent knew: tool results, files it
read, its reasoning. These tests run the real ``SessionManager`` allocator, the real session
map and, where a turn decides the outcome, the real dashboard turn. Only the agent process is
faked.
"""

from __future__ import annotations

import asyncio
import itertools
from unittest.mock import AsyncMock, MagicMock

import kas_workflow_helpers
import pytest
import pytest_asyncio
from test_kas_workflows_launch_keeps_parent_record import SID, _KasAgent
from test_kas_workflows_launch_settle import KEY, _resolved_as, _sessions, hooks  # noqa: F401
from test_kas_workflows_parity_routes import _Chat, _launch, kas  # noqa: F401
from turn_harness import Raise, SlotSpec, Step, TurnContext, TurnScript, run_turn

from kiro_crew import session, session_capabilities
from kiro_crew.acp.types import (
    ACP_BACKEND_CLAUDE,
    ACP_BACKEND_CODEX,
    ACP_BACKEND_KAS,
    ACP_BACKEND_KIRO,
    EVENT_COMPLETE,
    EVENT_TEXT_CHUNK,
    STOP_REASON_CANCELLED,
    STOP_REASON_END_TURN,
    AcpEvent,
)
from kiro_crew.config import KiroCrewConfig
from kiro_crew.providers.acp import AcpProvider
from kiro_crew.session import SessionManager, SpeculativeResumeRefused
from kiro_crew.session_map import COMPACTED_FLAG, SessionMap
from kiro_crew.testing.wait import async_wait_until, await_until

SLOT = "chat-1-abc"
CHAT = f"dashboard:{SLOT}"
BOT = "dashboard:member-helper"
CHANNEL = "discord:kirocrew:direct:7:gen1"

HARNESSES = (ACP_BACKEND_KAS, ACP_BACKEND_CLAUDE, ACP_BACKEND_CODEX)

_REPLY = AcpEvent(kind=EVENT_TEXT_CHUNK, text="the reply")
_DONE = AcpEvent(kind=EVENT_COMPLETE, stop_reason=STOP_REASON_END_TURN)
_STOPPED = AcpEvent(kind=EVENT_COMPLETE, stop_reason=STOP_REASON_CANCELLED)
_NOT_INSTALLED = "the harness is not installed"

#: What a dashboard turn asks and tells the session manager about its first turn.
_FIRST_TURN_CALLS = (
    "commit_provider_switch_replay_sid",
    "consume_first_turn_history_owed",
    "consume_provider_switch_replay",
    "first_turn_history_owed_pending",
    "forget_left_session",
    "mark_first_turn_history_owed",
    "mark_provider_switch_replay",
    "note_provider_switch_replay_delivered",
    "note_turn_landed",
    "provider_switch_replay_delivered",
    "provider_switch_replay_pending",
    "unlanded_marker_pending",
)


class _Crew:
    """A gateway with faked agent processes, whose next start runs on ``harness``.

    A start raises ``fault`` when it is set. ``asked`` gets one entry per started process: its
    harness, and the saved id it was asked to load or fork (``None`` for a fresh session). The
    load of a session in ``empty`` replays no turn.
    """

    def __init__(self) -> None:
        self.harness = ACP_BACKEND_KAS
        self.fault: BaseException | None = None
        self.empty: set[str] = set()
        self.asked: list[tuple[str, str | None]] = []
        self.starting = asyncio.Event()
        self.manager = self._boot()

    def _boot(self) -> SessionManager:
        cfg = KiroCrewConfig()
        cfg.session.pool_size = 0
        return SessionManager(cfg, provider_factory=self._provider)

    async def restart(self) -> None:
        await self.manager.close_all()
        self.manager = self._boot()

    def _provider(self, *_args, **_kwargs) -> MagicMock:
        harness, fault = self.harness, self.fault
        provider = MagicMock(spec=AcpProvider)
        provider.client = MagicMock()
        provider.client.backend = harness
        provider.client.resumed = False
        provider.client._session_id = ""
        provider.is_kas_backend = harness == ACP_BACKEND_KAS
        provider.is_process_alive.return_value = True
        provider.shutdown = AsyncMock()
        provider.cwd = ""
        provider.spawn_identity = ""
        provider._runtime = None
        provider._history_replay_needed = False
        provider.defer_replay_sid_promotion = False
        provider.kas_memory_mode = ""
        provider.kas_memory_new_mode = ""
        wanted: list[str] = []
        provider.client.set_resume_session_id = wanted.append
        provider.client.set_fork_request = lambda sid, _point: wanted.append(sid)

        async def start() -> None:
            saved = wanted[-1] if wanted else None
            self.asked.append((harness, saved))
            self.starting.set()
            await asyncio.sleep(0)
            if fault is not None:
                raise fault
            if saved in self.empty:
                provider._resume_refused_sid, saved = saved, None
            provider.client.resumed = saved is not None
            provider.client._session_id = saved or f"{harness}-session-{len(self.asked)}"

        provider.start = start
        return provider

    async def end(self, key: str = CHAT) -> None:
        """End *key*'s process and keep its saved id, as a harness change does."""
        self.manager.release(key)
        await self.manager.reset(key)

    async def open(self, harness: str, key: str = CHAT) -> bool:
        """Start *key* on *harness*, end it again, and answer whether it was resumed."""
        self.harness = harness
        _provider, _is_new, resumed = await self.manager.get_or_create(key)
        await self.end(key)
        return resumed

    async def fail(self, harness: str, key: str = CHAT, error: str = _NOT_INSTALLED) -> None:
        self.fault = RuntimeError(error)
        with pytest.raises(RuntimeError, match=error):
            await self.open(harness, key)
        self.fault = None

    async def dashboard_turn(self, harness: str, *events: Step) -> None:
        """Run a real dashboard turn on *harness*, whose agent answers with *events*."""
        self.harness = harness
        await self.manager.get_or_create(CHAT)

        def use_this_manager(ctx: TurnContext) -> None:
            for name in _FIRST_TURN_CALLS:
                getattr(ctx.state.sessions, name).side_effect = getattr(self.manager, name)

        script = TurnScript(events=events, setup=use_this_manager)
        await run_turn(script, slot=SlotSpec(key=SLOT))
        await self.end()


@pytest_asyncio.fixture
async def crew():
    crew = _Crew()
    yield crew
    await crew.manager.close_all()
    # No harness was ever given another one's id.
    assert all(saved is None or saved.startswith(harness) for harness, saved in crew.asked)


async def _start_fails(crew: _Crew) -> None:
    await crew.fail(ACP_BACKEND_CLAUDE)


async def _start_fails_twice(crew: _Crew) -> None:
    await crew.fail(ACP_BACKEND_CLAUDE)
    await crew.fail(ACP_BACKEND_CLAUDE)


async def _start_is_cancelled(crew: _Crew) -> None:
    crew.fault = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await crew.open(ACP_BACKEND_CLAUDE)
    crew.fault = None


async def _first_turn_fails(crew: _Crew) -> None:
    await crew.dashboard_turn(ACP_BACKEND_CLAUDE, Raise(RuntimeError("the agent went away")))


async def _first_turn_is_stopped(crew: _Crew) -> None:
    await crew.dashboard_turn(ACP_BACKEND_CLAUDE, _STOPPED)


async def _first_turn_fails_twice(crew: _Crew) -> None:
    await _first_turn_fails(crew)
    await _first_turn_fails(crew)


async def _first_turn_answers_in_part_then_fails(crew: _Crew) -> None:
    await crew.dashboard_turn(
        ACP_BACKEND_CLAUDE, _REPLY, Raise(RuntimeError("the agent went away"))
    )


async def _first_turn_answers_in_part_then_is_stopped(crew: _Crew) -> None:
    await crew.dashboard_turn(ACP_BACKEND_CLAUDE, _REPLY, _STOPPED)


async def _first_turn_lands(crew: _Crew) -> None:
    await crew.dashboard_turn(ACP_BACKEND_CLAUDE, _REPLY, _DONE)


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
@pytest.mark.parametrize(
    "move",
    [
        _start_fails,
        _start_fails_twice,
        _start_is_cancelled,
        _first_turn_fails,
        _first_turn_fails_twice,
        _first_turn_is_stopped,
    ],
)
async def test_going_back_resumes_a_conversation_the_new_harness_never_answered(
    crew, move, restart
):
    await crew.dashboard_turn(ACP_BACKEND_KAS, _REPLY, _DONE)
    await move(crew)
    if restart:
        await crew.restart()

    assert await crew.open(ACP_BACKEND_KAS) is True
    assert crew.asked[-1] == (ACP_BACKEND_KAS, "kas-session-1")


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
@pytest.mark.parametrize(
    "move",
    [
        _first_turn_answers_in_part_then_fails,
        _first_turn_answers_in_part_then_is_stopped,
        _first_turn_lands,
    ],
)
async def test_going_back_starts_fresh_once_the_new_harness_answered(crew, move, restart):
    """The old session does not hold what was said since, so it is not resumed."""
    await crew.dashboard_turn(ACP_BACKEND_KAS, _REPLY, _DONE)
    await move(crew)
    if restart:
        await crew.restart()

    assert await crew.open(ACP_BACKEND_KAS) is False
    assert crew.asked[-1] == (ACP_BACKEND_KAS, None)


async def _first_turn_ignores_stop(crew: _Crew, presses: int, answered: bool = False) -> None:
    """The first turn hangs, so Stop ends its session and starts an empty one in its place.

    A second press does not wait for the agent to react.
    """
    crew.harness = ACP_BACKEND_CLAUDE
    provider, _is_new, _resumed = await crew.manager.get_or_create(CHAT)
    crew.manager.mark_first_turn_history_owed(CHAT)
    if answered:
        crew.manager.forget_left_session(CHAT)
    provider.cancel = AsyncMock(return_value="timeout")
    provider.runtime_abort_target.return_value = None
    started = len(crew.asked)
    assert await crew.manager.stop_turn(CHAT, force=presses == 2) == "hard"
    await async_wait_until(lambda: len(crew.asked) > started)
    await async_wait_until(lambda: not crew.manager._background_tasks)


async def _change_harness(crew: _Crew) -> None:
    """End the live session as the dashboard does when a chat changes its harness."""
    await crew.manager.reset(CHAT, forget_unused_start=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("presses", [1, 2])
async def test_going_back_resumes_after_the_new_harness_ignored_a_stop(crew, presses):
    await crew.dashboard_turn(ACP_BACKEND_KAS, _REPLY, _DONE)
    await _first_turn_ignores_stop(crew, presses)
    await _change_harness(crew)

    assert await crew.open(ACP_BACKEND_KAS) is True
    assert crew.asked[-1] == (ACP_BACKEND_KAS, "kas-session-1")


@pytest.mark.asyncio
@pytest.mark.parametrize("presses", [1, 2])
@pytest.mark.parametrize("answered", [False, True], ids=["restarted-gateway", "half-an-answer"])
async def test_going_back_after_an_ignored_stop_starts_fresh(crew, answered, presses):
    """After half an answer, and when the gateway restarts before the chat goes back."""
    await crew.dashboard_turn(ACP_BACKEND_KAS, _REPLY, _DONE)
    await _first_turn_ignores_stop(crew, presses, answered)
    await (_change_harness(crew) if answered else crew.restart())

    assert await crew.open(ACP_BACKEND_KAS) is False
    assert crew.asked[-1] == (ACP_BACKEND_KAS, None)


async def _start_before_anyone_types(crew: _Crew, harness: str) -> None:
    """Start as a workflow launch does: resume the saved session, else a fresh one."""
    crew.harness = harness
    with pytest.raises(SpeculativeResumeRefused):
        await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)
    await crew.manager.get_or_create(CHAT, speculative=True)
    crew.manager.release(CHAT)


_ENDS_OF_AN_UNUSED_SESSION = {
    "harness changed": _change_harness,
    "chat closed": lambda crew: crew.manager.remove(CHAT, forget_unused_start=True),
    "left idle": lambda crew: crew.manager.remove_if_unclaimed(CHAT),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("harness", [ACP_BACKEND_CLAUDE, ACP_BACKEND_KIRO], ids=["claude", "kiro"])
@pytest.mark.parametrize("end", _ENDS_OF_AN_UNUSED_SESSION.values(), ids=_ENDS_OF_AN_UNUSED_SESSION)
async def test_a_new_session_nobody_used_gives_its_place_back(crew, end, harness):
    await crew.open(ACP_BACKEND_KAS)
    await _start_before_anyone_types(crew, harness)
    await end(crew)

    assert await crew.open(ACP_BACKEND_KAS) is True


def _workflow_sessions(monkeypatch) -> SessionManager:
    """A session manager for the real launch route, on faked Kiro Agent processes."""

    def resume(client, sid: str) -> None:
        client.resumed, client.session_id, client._session_id = True, sid, sid

    client = kas_workflow_helpers._Inner
    monkeypatch.setattr(client, "resumed", False, raising=False)
    monkeypatch.setattr(client, "set_resume_session_id", resume, raising=False)
    # The map takes only an ACP provider's session, which the fake is not by itself.
    monkeypatch.setattr(session, "_is_acp_provider", lambda _provider: True)
    _resolved_as(monkeypatch, "a1")
    return _sessions(_KasAgent())


@pytest.mark.asyncio
@pytest.mark.usefixtures("kas", "hooks")
async def test_a_workflow_runs_on_the_old_session_when_its_harness_is_back(tmp_path, monkeypatch):
    """The default changed and changed back, and the chat was only looked at in between."""
    sessions = _workflow_sessions(monkeypatch)
    sessions._session_map.set(KEY, "kas-1", provider="kas")
    try:
        monkeypatch.setattr(session, "_provider_label", lambda _provider: "claude_code")
        with pytest.raises(SpeculativeResumeRefused):
            await sessions.get_or_create(KEY, agent="a1", speculative=True, speculative_resume=True)
        monkeypatch.setattr(session, "_provider_label", lambda _provider: "kas")
        status, body = await _launch(_Chat(str(tmp_path), agent="a1"), sessions)
        ran_on = sessions._session_map.mapped_sid(KEY)
    finally:
        await sessions.close_all()

    assert status == 200, body
    assert ran_on == "kas-1"


@pytest.mark.asyncio
@pytest.mark.usefixtures("kas", "hooks")
async def test_a_workflow_started_before_anyone_types_drops_the_old_session(tmp_path, monkeypatch):
    """It would not know the run, whose row and summary are in this chat."""
    sessions = _workflow_sessions(monkeypatch)
    sessions._session_map.set(KEY, "claude-1", provider="claude_code")
    try:
        status, body = await _launch(_Chat(str(tmp_path), agent="a1"), sessions)
        ran_on = sessions._session_map.mapped_sid(KEY)
        await sessions.reset(KEY, forget_unused_start=True)
    finally:
        await sessions.close_all()

    assert status == 200, body
    assert ran_on == SID
    assert not sessions._session_map.has_sid(KEY)


@pytest.mark.asyncio
async def test_a_critical_context_reset_keeps_no_way_back(crew):
    """It throws the conversation away, whichever session holds it."""
    await crew.open(ACP_BACKEND_KAS)
    await _start_before_anyone_types(crew, ACP_BACKEND_CLAUDE)
    await crew.manager.reset(CHAT, clear_conversation=True, forget_unused_start=True)

    assert await crew.open(ACP_BACKEND_KAS) is False


_START_FAILS, _NO_ANSWER, _CUT_OFF, _LANDS = "start fails", "no answer", "cut off", "lands"


async def _move(crew: _Crew, harness: str, ends: str, key: str) -> str:
    """One turn's calls on the session manager, as the dashboard makes them."""
    crew.harness = harness
    crew.fault = RuntimeError(_NOT_INSTALLED) if ends == _START_FAILS else None
    try:
        provider, is_new, resumed = await crew.manager.get_or_create(key)
    except RuntimeError:
        return ""
    if is_new and not resumed:
        crew.manager.mark_first_turn_history_owed(key)
    if ends in (_CUT_OFF, _LANDS):
        crew.manager.forget_left_session(key)
    if ends == _LANDS:
        crew.manager.commit_provider_switch_replay_sid(key)
        crew.manager.consume_first_turn_history_owed(key)
        crew.manager.note_turn_landed(key)
    await crew.end(key)
    return provider.client._session_id


#: The moves that leave a chat's map entry in each of its states.
_HISTORIES = {
    "new chat": [],
    "nothing landed yet": [(ACP_BACKEND_KAS, _NO_ANSWER)],
    "holds a conversation": [(ACP_BACKEND_KAS, _LANDS)],
    "left it for a silent harness": [(ACP_BACKEND_KAS, _LANDS), (ACP_BACKEND_CLAUDE, _NO_ANSWER)],
}


@pytest.mark.asyncio
@pytest.mark.parametrize("history", _HISTORIES.values(), ids=_HISTORIES)
async def test_each_start_is_asked_for_the_session_that_holds_the_conversation(crew, history):
    """Every move from every state, then a start on each harness, one chat per case.

    That session is the one the last landed turn ran on, or none once a session that never
    got the conversation has answered in part. Its own harness is asked to load it, and any
    other one starts empty.
    """
    moves = itertools.product(HARNESSES, (_START_FAILS, _NO_ANSWER, _CUT_OFF, _LANDS))
    for number, (move, then) in enumerate(itertools.product(moves, HARNESSES)):
        holder = ""
        for harness, ends in [*history, move, (then, _START_FAILS)]:
            session = await _move(crew, harness, ends, f"dashboard:chat-{number}-walk")
            wanted = holder if holder.startswith(f"{harness}-") else None
            assert crew.asked[-1] == (harness, wanted), (move, then)
            if ends == _LANDS:
                holder = session
            elif ends == _CUT_OFF and session != holder:
                holder = ""


@pytest.mark.asyncio
@pytest.mark.parametrize("key", [BOT, CHANNEL])
async def test_a_bot_chat_and_a_channel_chat_go_back_after_a_failed_start(crew, key):
    await crew.open(ACP_BACKEND_KAS, key)
    await crew.fail(ACP_BACKEND_CLAUDE, key)

    assert await crew.open(ACP_BACKEND_KAS, key) is True


@pytest.mark.asyncio
@pytest.mark.parametrize("opened_by_dashboard", [False, True])
async def test_a_landed_channel_turn_drops_the_session_the_chat_left(crew, opened_by_dashboard):
    """A channel turn settles no first-turn debt, its own or a dashboard turn's."""
    await crew.open(ACP_BACKEND_KAS, CHANNEL)
    crew.harness = ACP_BACKEND_CLAUDE
    await crew.manager.get_or_create(CHANNEL)
    if opened_by_dashboard:
        crew.manager.mark_first_turn_history_owed(CHANNEL)
    crew.manager.note_turn_landed(CHANNEL)
    await crew.end(CHANNEL)

    assert await crew.open(ACP_BACKEND_KAS, CHANNEL) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("move", [_start_fails, _first_turn_fails])
async def test_a_rewind_after_the_move_does_not_bring_the_old_conversation_back(crew, move):
    """A rewind, a regenerate and a fresh start all drop the conversation this way."""
    await crew.dashboard_turn(ACP_BACKEND_KAS, _REPLY, _DONE)
    await move(crew)
    assert await crew.manager.discard_conversation(CHAT) is True

    assert await crew.open(ACP_BACKEND_KAS) is False


@pytest.mark.asyncio
async def test_a_fork_of_another_harness_session_is_not_requested(crew):
    """A rewind right after a failed start arms a fork of the session the map still names."""
    await crew.open(ACP_BACKEND_KAS)
    await crew.fail(ACP_BACKEND_CLAUDE)
    await crew.manager.discard_conversation(CHAT)
    crew.manager._session_map.set_native_fork(CHAT, "kas-session-1", "a-message-id")

    assert await crew.open(ACP_BACKEND_CLAUDE) is False
    assert crew.asked[-1] == (ACP_BACKEND_CLAUDE, None)


async def _another_start_registers(crew: _Crew) -> None:
    await crew.manager.get_or_create(CHAT)
    crew.manager.release(CHAT)


async def _the_conversation_is_reset(crew: _Crew) -> None:
    crew.manager._session_map.clear_sid(CHAT)


async def _the_chat_is_deleted(crew: _Crew) -> None:
    crew.manager._session_map.delete(CHAT)


@pytest.mark.asyncio
@pytest.mark.parametrize("forked", [False, True], ids=["session", "fork"])
@pytest.mark.parametrize(
    "change", [_another_start_registers, _the_conversation_is_reset, _the_chat_is_deleted]
)
async def test_a_start_whose_map_entry_changes_under_it_is_not_given_the_old_id(
    crew, monkeypatch, change, forked
):
    """A start reads the map, prepares in a worker thread, then compares the harnesses."""
    await crew.open(ACP_BACKEND_KAS)
    if forked:
        await crew.manager.discard_conversation(CHAT)
        crew.manager._session_map.set_native_fork(CHAT, "kas-session-1", "a-message-id")
    loop = asyncio.get_running_loop()
    prepare = session_capabilities.prepare_runtime

    def change_then_prepare(*args):
        monkeypatch.setattr(session_capabilities, "prepare_runtime", prepare)
        asyncio.run_coroutine_threadsafe(change(crew), loop).result(timeout=20)
        return prepare(*args)

    monkeypatch.setattr(session_capabilities, "prepare_runtime", change_then_prepare)
    crew.harness = ACP_BACKEND_CLAUDE
    await crew.manager.get_or_create(CHAT)
    await crew.end()

    assert {saved for harness, saved in crew.asked if harness == ACP_BACKEND_CLAUDE} == {None}


@pytest.mark.asyncio
async def test_two_chats_that_move_at_once_do_not_share_an_outcome(crew):
    other = "dashboard:chat-2-def"
    for key in (CHAT, other):
        await crew.open(ACP_BACKEND_KAS, key)

    crew.fault = RuntimeError(_NOT_INSTALLED)
    crew.harness = ACP_BACKEND_CLAUDE
    crew.starting.clear()
    failing = asyncio.ensure_future(crew.manager.get_or_create(CHAT))
    await await_until(crew.starting)
    crew.fault = None
    await crew.manager.get_or_create(other)
    crew.manager.note_turn_landed(other)
    with pytest.raises(RuntimeError, match=_NOT_INSTALLED):
        await failing
    await crew.end(other)

    assert await crew.open(ACP_BACKEND_KAS) is True
    assert await crew.open(ACP_BACKEND_KAS, other) is False


@pytest.mark.asyncio
async def test_a_prefetch_on_another_harness_starts_no_process(crew):
    """The saved id stays, so every focus of the tab prefetches it."""
    await crew.open(ACP_BACKEND_KAS)
    crew.harness = ACP_BACKEND_CLAUDE
    for _focus in range(2):
        with pytest.raises(SpeculativeResumeRefused):
            await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)

    assert crew.asked == [(ACP_BACKEND_KAS, None)]
    crew.harness = ACP_BACKEND_KAS
    with pytest.raises(SpeculativeResumeRefused):  # a fresh start would replace the old session
        await crew.manager.get_or_create(CHAT, speculative=True)
    # Back on its own harness, the session is prefetched again, before anyone types.
    await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)
    assert crew.asked[-1] == (ACP_BACKEND_KAS, "kas-session-1")
    assert crew.manager._allocation_state.other_harness_sids == {}


@pytest.mark.asyncio
async def test_a_failed_start_leaves_the_old_harness_its_prefetch(crew):
    await crew.open(ACP_BACKEND_KAS)
    await crew.fail(ACP_BACKEND_CLAUDE)
    crew.harness = ACP_BACKEND_KAS
    await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)

    assert crew.asked[-1] == (ACP_BACKEND_KAS, "kas-session-1")


@pytest.mark.asyncio
@pytest.mark.parametrize("ends", ["looked at", _START_FAILS, _NO_ANSWER])
async def test_an_empty_old_session_does_not_block_a_workflow_once_its_harness_is_back(crew, ends):
    """The gateway crashed before anyone used it, so no harness has anything to load."""
    crew.manager._session_map.set(CHAT, "kas-empty", provider="kas")
    crew.empty.add("kas-empty")
    if ends == "looked at":
        crew.harness = ACP_BACKEND_CLAUDE
        with pytest.raises(SpeculativeResumeRefused):
            await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)
    else:
        await _move(crew, ACP_BACKEND_CLAUDE, ends, CHAT)
        crew.fault = None

    await _start_before_anyone_types(crew, ACP_BACKEND_KAS)
    assert crew.asked[-1] == (ACP_BACKEND_KAS, None)


@pytest.mark.asyncio
async def test_a_message_still_resumes_an_old_session_that_an_early_start_could_not_load(crew):
    await crew.open(ACP_BACKEND_KAS)
    await crew.fail(ACP_BACKEND_CLAUDE)
    crew.harness = ACP_BACKEND_KAS
    crew.empty.add("kas-session-1")
    with pytest.raises(SpeculativeResumeRefused):
        await crew.manager.get_or_create(CHAT, speculative=True, speculative_resume=True)
    crew.empty.clear()

    assert await crew.open(ACP_BACKEND_KAS) is True


# Below, every step opens the map again, so each one is on disk before the next.


@pytest.mark.parametrize("bare", [False, True], ids=["every-field", "id-only"])
def test_the_left_session_comes_back_as_it_was(bare):
    """What the entry said of it, and nothing the session that replaced it wrote."""
    if bare:
        SessionMap().set(CHAT, "old-1")
    else:
        SessionMap().set(CHAT, "old-1", provider="kas", cwd="/project", kas_memory="granted")
        SessionMap().mark_sid_head(CHAT, "old-1")
        SessionMap().set_flag(CHAT, COMPACTED_FLAG, True)

    def described() -> dict:
        entry = SessionMap()._data[CHAT]
        fields = ("sid", "provider", "cwd", "kas_memory", "head_sid", "unlanded_sid")
        compacted = SessionMap().get_flag(CHAT, COMPACTED_FLAG)
        return {"compacted": compacted, **{field: entry.get(field) for field in fields}}

    before = described()
    SessionMap().leave_session(CHAT)
    assert not SessionMap().has_sid(CHAT)
    SessionMap().set(CHAT, "new-1", provider="claude_code", cwd="/elsewhere")
    SessionMap().set_flag(CHAT, COMPACTED_FLAG, bare)
    SessionMap().mark_sid_unlanded(CHAT, "new-1")
    assert described() != before

    SessionMap().return_to_left_session(CHAT)
    assert described() == before


def _leave_for(new_sid: str, provider: str) -> None:
    """Leave the mapped session for *new_sid*, which has not answered."""
    SessionMap().leave_session(CHAT)
    SessionMap().set(CHAT, new_sid, provider=provider)
    SessionMap().mark_sid_unlanded(CHAT, new_sid)


def _it_answers() -> None:
    SessionMap().forget_left_session(CHAT)


def _the_conversation_is_discarded() -> None:
    SessionMap().clear_sid(CHAT)


def _a_cold_start_finds_it_landed() -> None:
    SessionMap().clear_sid_unlanded(CHAT)


def _a_cold_start_finds_the_id_cleared_by_an_older_version() -> None:
    session_map = SessionMap()
    session_map._data[CHAT]["sid"] = ""  # that version does not know ``left_session``
    session_map._save()


def _an_older_version_maps_another_session() -> None:
    session_map = SessionMap()
    session_map._data[CHAT] |= {"sid": "claude-2", "unlanded_sid": "claude-2"}
    session_map._save()


@pytest.mark.parametrize(
    "event",
    [
        _it_answers,
        _the_conversation_is_discarded,
        _a_cold_start_finds_it_landed,
        _a_cold_start_finds_the_id_cleared_by_an_older_version,
        _an_older_version_maps_another_session,
    ],
)
def test_the_left_session_is_dropped_for_good_when(event):
    """The next session's silent first turn does not bring it back either."""
    SessionMap().set(CHAT, "kas-1", provider="kas")
    _leave_for("claude-1", "claude_code")
    event()
    SessionMap().return_to_left_session(CHAT)
    assert SessionMap().mapped_sids_by_key().get(CHAT) != "kas-1"
    SessionMap().set(CHAT, "claude-2", provider="claude_code")
    SessionMap().mark_sid_unlanded(CHAT, "claude-2")
    SessionMap().return_to_left_session(CHAT)

    assert SessionMap().mapped_sid(CHAT) == "claude-2"


def test_the_session_that_never_answered_still_finds_its_chat():
    """A Kiro Agent workflow run names the session it was started from."""
    SessionMap().set(CHAT, "claude-1", provider="claude_code")
    _leave_for("kas-2", "kas")
    SessionMap().return_to_left_session(CHAT)

    assert SessionMap().sids_by_key()[CHAT] == ("claude-1", "kas-2")


def test_a_folder_the_user_removed_does_not_come_back_with_the_left_session():
    SessionMap().set(CHAT, "kas-1", provider="kas", cwd="/project")
    _leave_for("claude-1", "claude_code")
    SessionMap().clear_cwd(CHAT)
    SessionMap().return_to_left_session(CHAT)

    assert SessionMap().mapped_sid(CHAT) == "kas-1"
    assert SessionMap().get_cwd(CHAT) == ""
