"""A chat goes on with the harness that gave its last answer when the default harness changes.

The gateway's own parts run here: the provider factory with its selection gate, the
``SessionManager`` allocator, the session map, the transcripts and, where a turn decides the
outcome, the dashboard turn. Only the agent process and the check of what is installed are faked:
a start records which harness it is and which saved session it was asked to load.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from aiohttp.test_utils import TestClient, TestServer
from test_optimizer import _optimize_app
from turn_harness import Do, Raise, SlotSpec, Step, TurnContext, TurnRecord, TurnScript, run_turn

from kiro_crew import background_compaction_scope, chat_harness, members
from kiro_crew.acp.types import (
    EVENT_COMPLETE,
    EVENT_TEXT_CHUNK,
    STOP_REASON_CANCELLED,
    STOP_REASON_END_TURN,
    AcpEvent,
)
from kiro_crew.agent_sdk import backend_install, backends
from kiro_crew.autonudge_judge import collect_evidence
from kiro_crew.channel_transcript_migration import migrate_channel_transcripts
from kiro_crew.config import KiroCrewConfig, live
from kiro_crew.config.paths import config_dir
from kiro_crew.crewmate_harness import crewmate_backend_pin
from kiro_crew.dashboard.chat_handlers import _generate_state, configured_backend_for_session
from kiro_crew.dashboard.chat_harness_move import helper_harness
from kiro_crew.dashboard.chat_summary import _should_summarize
from kiro_crew.dashboard.chat_turn.model_fallback import _live_session_off_slot_backend
from kiro_crew.history import ConversationLog
from kiro_crew.providers.acp import AcpProvider
from kiro_crew.session import SessionManager
from kiro_crew.session_map import SessionMap
from kiro_crew.testing.wait import async_wait_until

KAS, CLAUDE, CODEX = (
    backends.ACP_BACKEND_KAS,
    backends.ACP_BACKEND_CLAUDE,
    backends.ACP_BACKEND_CODEX,
)
SLOT = "chat-1-abc"
CHAT = f"dashboard:{SLOT}"
THREAD = "slack:1700000000.000100"
JOB = "cron:0a1b2c3d"

_REPLY = AcpEvent(kind=EVENT_TEXT_CHUNK, text="the reply")
_DONE = AcpEvent(kind=EVENT_COMPLETE, stop_reason=STOP_REASON_END_TURN)
_STOPPED = AcpEvent(kind=EVENT_COMPLETE, stop_reason=STOP_REASON_CANCELLED)

#: What a dashboard turn tells the session manager about its first turn.
_TURN_CALLS = (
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


class _Gateway:
    """A gateway whose agent processes are faked. ``asked`` has one entry per started process:
    its harness, and the saved session it was asked to load."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str | None]] = []
        self.fault: Exception | None = None
        self.cfg = KiroCrewConfig()
        self.cfg.session.pool_size = 0
        self.log = ConversationLog()
        self.manager: SessionManager
        self.turn: TurnRecord

    def boot(self) -> None:
        session_map = SessionMap()
        chat_harness.load(session_map, self.log)
        self.manager = SessionManager(
            self.cfg,
            provider_factory=self.cfg.create_provider_factory(),
            session_map=session_map,
        )

    async def set_default(self, harness: str, *, restart: bool = False) -> None:
        self.cfg.agent.acp_backend = harness
        if restart:
            await self.restart()

    async def restart(self) -> None:
        await self.manager.close_all()
        await async_wait_until(lambda: not chat_harness._unsaved)
        with chat_harness._save_lock:  # the save that cleared it has finished
            self.boot()

    async def start(self, provider: AcpProvider) -> None:
        backend, client = provider.capabilities.backend, provider.client
        saved, client._resume_session_id = client._resume_session_id, None
        self.asked.append((str(backend), saved))
        await asyncio.sleep(0)
        if self.fault is not None:
            raise self.fault
        client._resumed = saved is not None
        client._session_id = saved or f"{backend}-session-{len(self.asked)}"

    async def message(self, key: str = CHAT, *events: Step) -> str:
        """Send a message, let *events* answer it, end the process; the harness that ran it.

        A dashboard chat runs a real dashboard turn; another key makes that turn's calls.
        """
        provider, _is_new, _resumed = await self.manager.get_or_create(key)
        harness = str(provider.capabilities.backend)
        if key == CHAT:

            def use_this_manager(ctx: TurnContext) -> None:
                for name in _TURN_CALLS:
                    getattr(ctx.state.sessions, name).side_effect = getattr(self.manager, name)

            script = TurnScript(events=events or (_REPLY, _DONE), setup=use_this_manager)
            self.turn = await run_turn(script, slot=SlotSpec(key=SLOT))
        else:
            self.manager.note_turn_landed(key)
        self.manager.release(key)
        await self.manager.reset(key)
        return harness


def _installed(monkeypatch, backend: str, installed: str = backend_install.INSTALLED, **fields):
    state = backend_install.BackendInstallState(backend, backend, installed, **fields)
    monkeypatch.setitem(backend_install._PROBES, backend, lambda: state)
    backend_install.clear_probe_cache()


@pytest.fixture(autouse=True)
def _all_installed(monkeypatch):
    monkeypatch.setattr(backends, "selectable_backends", lambda: frozenset({KAS, CLAUDE, CODEX}))
    for backend in (KAS, CLAUDE, CODEX):
        _installed(monkeypatch, backend)
    yield
    backend_install.clear_probe_cache()


@pytest_asyncio.fixture
async def gateway(monkeypatch):
    gateway = _Gateway()
    monkeypatch.setattr(AcpProvider, "start", lambda provider: gateway.start(provider))
    monkeypatch.setattr(AcpProvider, "shutdown", AsyncMock())
    monkeypatch.setattr(AcpProvider, "is_process_alive", lambda _provider: True)
    gateway.boot()
    yield gateway
    await gateway.manager.close_all()
    # No harness was ever given another one's session.
    assert all(saved is None or saved.startswith(harness) for harness, saved in gateway.asked)


# ── who the chat goes on with ───────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
@pytest.mark.parametrize("key", [CHAT, THREAD, JOB], ids=["chat", "chat-app-thread", "job"])
@pytest.mark.parametrize(("was", "now"), [(KAS, CLAUDE), (CLAUDE, KAS), (CODEX, CLAUDE)])
async def test_an_old_chat_resumes_its_own_session_after_the_default_changes(
    gateway, was, now, key, restart
):
    await gateway.set_default(was)
    assert await gateway.message(key) == was
    await gateway.set_default(now, restart=restart)

    assert await gateway.message(key) == was
    # A job's session is never saved: each start of it is a fresh one.
    saved = None if key == JOB else f"{was}-session-1"
    assert gateway.asked == [(was, None), (was, saved)]
    assert await gateway.message("dashboard:chat-2-new") == now


@pytest.mark.asyncio
async def test_a_chat_that_never_answered_runs_on_the_new_default(gateway):
    await gateway.manager.get_or_create(CHAT)
    await gateway.manager.reset(CHAT)
    await gateway.set_default(CLAUDE, restart=True)

    assert await gateway.message() == CLAUDE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "events",
    [(_REPLY, _STOPPED), (_REPLY, Raise(RuntimeError("the agent went away")))],
    ids=["stopped", "broke-off"],
)
async def test_a_first_turn_that_ends_early_keeps_the_chat_where_it_ran(gateway, events):
    await gateway.message(CHAT, *events)
    await gateway.set_default(CLAUDE, restart=True)

    assert await gateway.message() == KAS


@pytest.mark.asyncio
async def test_a_chat_created_on_a_named_harness_follows_its_pick(gateway):
    members.note_session_backend_pick(SLOT, CODEX)
    await gateway.manager.get_or_create(CHAT, backend_override=CODEX)
    gateway.manager.note_turn_landed(CHAT)
    await gateway.set_default(CLAUDE)

    assert configured_backend_for_session(CHAT, gateway.cfg) == CODEX
    assert not chat_harness.has_record(CHAT)


@pytest.mark.asyncio
async def test_an_apps_chat_gets_no_record_and_follows_the_default(gateway):
    provider, _is_new, _resumed = await gateway.manager.get_or_create(CHAT)
    provider.owning_app = "some-app"
    gateway.manager.forget_left_session(CHAT)
    gateway.manager.note_turn_landed(CHAT)
    await gateway.manager.reset(CHAT)
    await gateway.set_default(CLAUDE)

    assert not chat_harness.has_record(CHAT)
    assert await gateway.message() == CLAUDE


@pytest.mark.asyncio
async def test_with_one_harness_the_answers_are_those_of_a_chat_with_no_record(gateway):
    await gateway.message()
    assert chat_harness.has_record(CHAT)

    for key in (CHAT, "dashboard:chat-2-new"):
        assert configured_backend_for_session(key, gateway.cfg) == KAS
        assert crewmate_backend_pin(gateway.cfg, key) is None
        assert chat_harness.stays_on(key, KAS) is None
    assert chat_harness.harnesses_stayed_on(KAS) == set()


# ── the owner's yes, and the way back ───────────────────────────────────────


@pytest.mark.asyncio
async def test_the_yes_takes_the_chat_to_the_default_with_its_next_message(gateway):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    chat_harness.follow_default(CHAT, CLAUDE)

    assert await gateway.message() == CLAUDE
    # From now on Claude Code is the harness that gave the last answer.
    await gateway.set_default(CODEX, restart=True)
    assert await gateway.message() == CLAUDE


@pytest.mark.asyncio
async def test_the_chat_says_once_where_its_harness_changes(gateway):
    async def said() -> list[tuple[str, dict]]:
        await gateway.message()
        rows = [(row["content"], row["meta"]) for row in gateway.turn.rows("notice")]
        return [(text, meta["notice_args"]) for text, meta in rows if "notice_args" in meta]

    assert await said() == []
    await gateway.set_default(CLAUDE)
    assert await said() == []
    chat_harness.follow_default(CHAT, CLAUDE)
    text = "Runs on Claude Code from here. Older messages were sent along as text."
    assert await said() == [(text, {"harness": "claude"})]
    assert await said() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
async def test_staying_brings_the_old_session_back_when_the_default_never_answered(
    gateway, restart
):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    chat_harness.follow_default(CHAT, CLAUDE)
    assert await gateway.message(CHAT, Raise(RuntimeError("usage limit reached"))) == CLAUDE
    if restart:
        await gateway.restart()
    chat_harness.stay(CHAT)

    assert await gateway.message() == KAS
    assert gateway.asked[-1] == (KAS, "kas-session-1")


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
async def test_staying_holds_after_the_default_broke_off_in_the_middle_of_an_answer(
    gateway, restart
):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    chat_harness.follow_default(CHAT, CLAUDE)
    broken_off = (_REPLY, Raise(RuntimeError("the agent went away")))
    assert await gateway.message(CHAT, *broken_off) == CLAUDE
    chat_harness.stay(CHAT)
    if restart:
        await gateway.restart()

    assert await gateway.message() == KAS
    # Its old session does not hold those words, so the older messages go along as text.
    assert gateway.asked[-1] == (KAS, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
@pytest.mark.parametrize("spoke", [False, True], ids=["before-its-first-word", "after-it"])
async def test_staying_counts_while_the_default_still_answers(gateway, spoke, restart):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    chat_harness.follow_default(CHAT, CLAUDE)
    press = Do(lambda _ctx: chat_harness.stay(CHAT))
    events = (_REPLY, press, _DONE) if spoke else (press, _REPLY, _DONE)
    assert await gateway.message(CHAT, *events) == CLAUDE
    if restart:
        await gateway.restart()

    assert await gateway.message() == KAS


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True], ids=["same-gateway", "restarted-gateway"])
async def test_a_yes_is_for_the_harness_that_was_the_default_then(gateway, restart):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    chat_harness.follow_default(CHAT, CLAUDE)
    await gateway.set_default(CODEX, restart=restart)

    assert await gateway.message() == KAS


@pytest.mark.asyncio
async def test_a_program_that_still_runs_is_replaced_once_the_chat_belongs_elsewhere(gateway):
    slot = SimpleNamespace(key=SLOT, linked_session_key="", backend="", _app="")
    state = SimpleNamespace(sessions=gateway.manager)
    await gateway.message()
    await gateway.manager.get_or_create(CHAT)
    await gateway.set_default(CLAUDE)
    assert not _live_session_off_slot_backend(state, slot)

    chat_harness.follow_default(CHAT, CLAUDE)
    assert _live_session_off_slot_backend(state, slot)
    chat_harness.stay(CHAT)
    assert not _live_session_off_slot_backend(state, slot)


# ── a harness that cannot start ─────────────────────────────────────────────

_REASONS = {
    chat_harness.NOT_ALLOWED: "isn't allowed on this computer any more",
    chat_harness.NOT_INSTALLED: "isn't installed on this computer any more",
    chat_harness.RESTART_REQUIRED: "Restart Kiro Crew, then try again.",
}


def _break(monkeypatch, reason: str) -> None:
    if reason == chat_harness.NOT_ALLOWED:
        monkeypatch.setattr(backends, "selectable_backends", lambda: frozenset({KAS, CLAUDE}))
    else:
        restart = reason == chat_harness.RESTART_REQUIRED
        found = backend_install.INSTALLED if restart else backend_install.MISSING
        _installed(monkeypatch, CODEX, found, restart_required=restart)


@pytest.mark.asyncio
@pytest.mark.parametrize("key", [CHAT, THREAD, JOB], ids=["chat", "chat-app-thread", "job"])
@pytest.mark.parametrize("reason", _REASONS)
async def test_a_harness_that_cannot_start_is_refused_and_nothing_is_sent(
    gateway, monkeypatch, reason, key
):
    await gateway.set_default(CODEX)
    await gateway.message(key)
    await gateway.set_default(CLAUDE)
    _break(monkeypatch, reason)

    # A chat app's thread can't be moved, so it hears what helps there.
    says = "Start a new conversation to go on with Claude Code." if key == THREAD else ""
    with pytest.raises(chat_harness.ChatHarnessUnavailable, match=says or _REASONS[reason]) as no:
        await gateway.message(key)

    assert no.value.code == chat_harness.CHAT_HARNESS_UNAVAILABLE_CODE
    assert (no.value.stored, no.value.default, no.value.reason) == (CODEX, CLAUDE, reason)
    assert ("This job's chat" in str(no.value)) is (key == JOB)
    assert gateway.asked == [(CODEX, None)]
    chat_harness.follow_default(key, CLAUDE)
    assert await gateway.message(key) == CLAUDE


@pytest.mark.asyncio
async def test_a_failed_start_of_the_own_harness_sends_nothing_to_the_default(gateway):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    gateway.fault = RuntimeError("the sign-in has expired")

    with pytest.raises(RuntimeError, match="sign-in"):
        await gateway.message()
    gateway.fault = None

    assert await gateway.message() == KAS
    assert gateway.asked[1:] == [(KAS, "kas-session-1"), (KAS, "kas-session-1")]


@pytest.mark.asyncio
async def test_a_slow_install_check_holds_up_no_other_chat(gateway, monkeypatch):
    await gateway.message()
    await gateway.set_default(CLAUDE)
    asked, answer = threading.Event(), threading.Event()

    def slow() -> backend_install.BackendInstallState:
        asked.set()
        answer.wait(20)
        return backend_install.BackendInstallState(KAS, KAS, backend_install.INSTALLED)

    monkeypatch.setitem(backend_install._PROBES, KAS, slow)
    backend_install.clear_probe_cache()
    waiting = asyncio.create_task(gateway.message())
    await asyncio.to_thread(asked.wait, 20)

    assert await gateway.message("dashboard:chat-2-new") == CLAUDE
    assert not waiting.done()
    answer.set()
    assert await waiting == KAS


# ── the record ──────────────────────────────────────────────────────────────


def _saved_chat(log: ConversationLog, key: str, *roles: str, created: float = 0, **meta) -> None:
    """A chat on disk whose rows were written at 1,000 seconds after the epoch."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(created))
    rows = [{"_type": "metadata", "created_at": stamp, **meta}]
    at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(1_000))
    rows += [{"role": role, "content": "some text", "ts": at} for role in roles]
    log._path(key).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _map(**entries: dict) -> None:
    (config_dir() / "session_map.json").write_text(json.dumps(entries), encoding="utf-8")


def _entry(provider: str, **fields) -> dict:
    return {"sid": f"{provider or 'none'}-sid", "provider": provider, **fields}


def _recorded() -> dict[str, str]:
    return {chat: record.harness for chat, record in (chat_harness._records or {}).items()}


@pytest.fixture
def log():
    log = ConversationLog()
    log.init()
    return log


def test_the_first_start_records_every_saved_chat_a_harness_worked_in(log):
    for name in ("claude", "kas", "acp", "bare", "left", "tools", "silent", "opened"):
        roles = {"tools": ("user", "tool"), "silent": ("user",), "opened": ()}
        _saved_chat(log, f"dashboard:{name}", *roles.get(name, ("user", "assistant")))
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _saved_chat(log, "dashboard:imported", "user", "assistant", created=2_000)
    _saved_chat(log, "dashboard:named", "user", "assistant", backend="codex")
    _saved_chat(log, "dashboard:of-an-app", "user", "assistant", app="some-app")
    _saved_chat(log, "dashboard:member-helper", "user", "assistant")
    _saved_chat(log, THREAD, "user", "assistant")
    _saved_chat(log, JOB, "user", "assistant")
    _saved_chat(log, "cron:ffffffff", "user", "assistant")
    _saved_chat(log, f"{JOB}:11223344", "user", "assistant")
    _saved_chat(log, "subagent:7", "user", "assistant")
    left = _entry("claude_code", replaced_by="codex-sid")
    _map(
        **{
            "dashboard:claude": _entry("claude_code"),
            "dashboard:kas": _entry("kas"),
            "dashboard:acp": _entry("acp"),
            "dashboard:bare": _entry(""),
            "dashboard:left": _entry("codex", unlanded_sid="codex-sid", left_session=left),
            "dashboard:tools": _entry("codex"),
            "dashboard:silent": _entry("codex"),
            "dashboard:opened": _entry("codex"),
            THREAD: _entry("codex"),
            JOB: _entry("claude_code"),
        }
    )

    chat_harness.load(SessionMap(), log)

    kiro = ("kas", "acp", "bare", "unmapped")
    assert _recorded() == {
        **dict.fromkeys(kiro, KAS),
        "claude": CLAUDE,
        "left": CLAUDE,
        "tools": CODEX,
        "slack_1700000000.000100": CODEX,
        "cron_0a1b2c3d": CLAUDE,
    }


def test_a_label_this_build_does_not_know_is_not_taken_for_kiro(log):
    for name in ("kiro", "newer", "broken"):
        _saved_chat(log, f"dashboard:{name}", "user", "assistant")
    broken = {"sid": "a", "provider": ["kas"]}
    _map(
        **{
            "dashboard:kiro": _entry("kas"),
            "dashboard:newer": _entry("a_newer_harness"),
            "dashboard:broken": broken,
        }
    )

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {"kiro": KAS}


def test_a_fork_nobody_has_written_in_yet_takes_its_parents_harness(log):
    _saved_chat(log, CHAT, "user", "assistant")
    _saved_chat(log, "dashboard:kiro", "user", "assistant")
    _saved_chat(log, "dashboard:unused", "user", "assistant", created=2_000, forked_from=CHAT)
    _saved_chat(log, "dashboard:used", "user", "assistant", forked_from=CHAT)
    _saved_chat(log, "dashboard:far", "user", "assistant", created=2_000, forked_from="dashboard:x")
    # Its parent's session was the removed Kiro CLI's, which the map does not hold.
    _saved_chat(
        log, "dashboard:older", "user", "assistant", created=2_000, forked_from="dashboard:used"
    )
    _map(**{CHAT: _entry("claude_code"), "dashboard:kiro": _entry("kas")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {
        SLOT: CLAUDE,
        "kiro": KAS,
        "unused": CLAUDE,
        "used": KAS,
        "older": KAS,
    }


def test_only_an_unused_fork_takes_its_parents_harness_also_from_another_fork(log):
    _saved_chat(log, CHAT, "user", "assistant")
    _saved_chat(log, "dashboard:first", "user", "assistant", created=2_000, forked_from=CHAT)
    _saved_chat(
        log, "dashboard:second", "user", "assistant", created=3_000, forked_from="dashboard:first"
    )
    # Closed after the second one was made.
    os.utime(log._path("dashboard:first"), (2**31, 2**31))
    # Its last answer is its own, from a harness the map does not name.
    _saved_chat(log, "dashboard:used", "user", "assistant", forked_from=CHAT)
    _map(**{CHAT: _entry("claude_code")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: CLAUDE, "first": CLAUDE, "second": CLAUDE}


@pytest.mark.parametrize("key", [THREAD, JOB], ids=["chat-app-thread", "job"])
def test_folding_an_old_copy_into_its_chat_keeps_the_record(log, key):
    """Every gateway start folds such copies in, after it has read the records."""
    link = {"linked_session_key": key} if key == JOB else {}
    copy = f"dashboard:{chat_harness.chat_of(key)}"
    _saved_chat(log, key, "user", "assistant", **link)
    _saved_chat(log, copy, "user", "assistant", "user", "assistant", closed=True)
    _map(**{key: _entry("kas")})
    chat_harness.load(SessionMap(), log)

    assert migrate_channel_transcripts(log) == 1

    assert log._path(key).exists() and chat_harness.stays_on(key, CLAUDE) == KAS


def test_a_chat_with_no_entry_is_not_guessed_where_kiro_never_ran(log):
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _map(**{"dashboard:other": _entry("claude_code")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {}


def test_an_unread_map_writes_no_file_and_the_next_start_fills_it(log, caplog):
    _saved_chat(log, CHAT, "user", "assistant")
    _map(**{CHAT: _entry("claude_code")})
    unread = SessionMap()
    unread._load_failed = True

    chat_harness.load(unread, log)

    assert not chat_harness._path().exists()
    assert "stays on its harness" in caplog.text
    chat_harness.note_answer(CHAT, KAS, KAS)
    assert not chat_harness._path().exists()
    chat_harness.load(SessionMap(), log)
    assert _recorded() == {SLOT: CLAUDE}


def test_a_map_that_did_not_parse_writes_no_file(log):
    _saved_chat(log, CHAT, "user", "assistant")
    (config_dir() / "session_map.json").write_text("{", encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert not chat_harness._path().exists()


def test_nothing_is_guessed_once_a_damaged_map_was_set_aside(log):
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _saved_chat(log, CHAT, "user", "assistant")
    _map(**{CHAT: _entry("kas")})
    (config_dir() / "session_map.json.corrupt-20261226T000000Z").write_text("{", encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: KAS}


def test_after_the_first_start_a_record_alone_decides(log):
    _map(**{CHAT: _entry("kas")})
    _saved_chat(log, CHAT, "user", "assistant")
    chat_harness.load(SessionMap(), log)
    _map(**{CHAT: _entry("codex"), "dashboard:later": _entry("codex")})
    _saved_chat(log, "dashboard:later", "user", "assistant")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: KAS}
    saved = json.loads(chat_harness._path().read_text(encoding="utf-8"))
    assert saved == {"chats": {SLOT: {"harness": KAS, "follow": ""}}}


@pytest.mark.parametrize(
    "damage",
    [
        "",
        "[]",
        "{",
        "{}",
        '{"chats": {"chat-1-abc": {"harness": "kas"}}}',
        '{"chats": {"chat-1-abc": {"harness": ["kas"], "follow": ""}}}',
    ],
)
def test_a_damaged_file_is_filled_again(log, damage):
    _map(**{CHAT: _entry("claude_code")})
    _saved_chat(log, CHAT, "user", "assistant")
    path = chat_harness._path()
    path.parent.mkdir()
    path.write_text(damage, encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: CLAUDE}


def test_a_failed_save_still_counts_and_the_next_finished_turn_tries_again(log, monkeypatch):
    chat_harness.load(SessionMap(), log)
    monkeypatch.setattr(chat_harness, "atomic_write", MagicMock(side_effect=OSError("disk full")))
    chat_harness.note_answer(CHAT, KAS, KAS)
    assert chat_harness.stays_on(CHAT, CLAUDE) == KAS
    monkeypatch.undo()

    chat_harness.note_answer(CHAT, KAS, KAS)

    assert SLOT in json.loads(chat_harness._path().read_text(encoding="utf-8"))["chats"]


@pytest.mark.asyncio
async def test_a_fresh_start_keeps_the_harness_and_a_delete_drops_the_record(gateway):
    await gateway.message()
    await gateway.message(THREAD)
    await gateway.set_default(CLAUDE)

    # An agent can start its chat afresh (``reset_conversation``); only the owner moves it.
    await gateway.manager.discard_conversation(CHAT, replay=False)
    assert await gateway.message() == KAS

    _saved_chat(gateway.log, THREAD, "user", "assistant")
    assert gateway.log.delete_session(THREAD)
    assert not chat_harness.has_record(THREAD)


def test_a_side_chat_runs_where_its_chat_does(log):
    chat_harness.load(SessionMap(), log)
    chat_harness.note_answer(CHAT, KAS, KAS)
    side = f"side:{SLOT}:2"
    assert chat_harness.stays_on(side, CLAUDE) == KAS
    # Its own answers say nothing about the chat.
    chat_harness.note_answer(side, CLAUDE, CLAUDE)
    assert _recorded() == {SLOT: KAS}


def test_a_side_chat_in_a_jobs_tab_runs_where_the_job_does(log):
    chat_harness.load(SessionMap(), log)
    chat_harness.note_answer(JOB, KAS, KAS)
    side = "side:cron-0a1b2c3d:1"
    assert chat_harness.stays_on(side, CLAUDE) is None

    tab = SimpleNamespace(key="cron-0a1b2c3d", linked_session_key=JOB)

    assert helper_harness(tab, CLAUDE) == KAS
    assert chat_harness.stays_on(side, CLAUDE) == KAS
    assert helper_harness(None, CLAUDE) == CLAUDE


# ── who else reads the chat's text ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_summary_of_a_chat_that_stays_runs_on_the_default(log, monkeypatch):
    chat_harness.load(SessionMap(), log)
    chat_harness.note_answer(CHAT, KAS, KAS)
    cfg = KiroCrewConfig()
    cfg.session_summary.enabled = True
    slot = SimpleNamespace(
        key=SLOT,
        linked_session_key="",
        messages=[{"role": "user", "content": "some text"}] * 9,
        _last_stop_reason=STOP_REASON_END_TURN,
    )
    provider = SimpleNamespace(harness_managed_compaction_backend=KAS, session_id="kas-sid")
    monkeypatch.setattr(background_compaction_scope, "window_in_scope", lambda _provider: True)

    async def summarized() -> tuple[bool, str, str, str]:
        in_background = background_compaction_scope.eligible(CHAT, provider, 80.0, cfg)
        asked_for = _should_summarize(cfg, slot, None, force=True)
        on_the_panel = await _generate_state(cfg, slot)
        return in_background, _should_summarize(cfg, slot, None), asked_for, on_the_panel

    assert await summarized() == (True, "", "", "ready")
    cfg.agent.acp_backend = CLAUDE
    skipped = "stays_on_other_harness"
    assert await summarized() == (False, skipped, skipped, "other_harness")
    chat_harness.follow_default(CHAT, CLAUDE)
    assert await summarized() == (False, skipped, skipped, "other_harness")
    chat_harness.note_answer(CHAT, CLAUDE, CLAUDE)
    assert await summarized() == (True, "", "", "ready")


@pytest.mark.asyncio
async def test_optimize_prompt_leaves_a_chat_that_stays_alone(gateway, monkeypatch):
    sent: list[str] = []

    async def stream(provider, _prompt, *_args, **_kwargs):
        sent.append(str(provider.capabilities.backend))
        for event in (_REPLY, _DONE):
            yield event

    monkeypatch.setattr(live, "snapshot", lambda: gateway.cfg)
    slot = SimpleNamespace(key=SLOT, linked_session_key="", backend="", _app="")
    app = _optimize_app(SimpleNamespace(sessions=gateway.manager, _slots={SLOT: slot}))
    # What the composer posts: the draft, and the chat's last messages.
    body = {"prompt": "do it again", "context": "an old answer", "slot": SLOT}

    await gateway.message()
    await gateway.set_default(CLAUDE)
    async with TestClient(TestServer(app)) as client:
        with monkeypatch.context() as optimizer:
            optimizer.setattr(AcpProvider, "stream", stream)
            response = await client.post("/api/optimizer/optimize", json=body)
            assert await response.json() == {"optimized": "do it again", "changed": False}
            assert sent == []
        chat_harness.follow_default(CHAT, CLAUDE)
        await gateway.message()
        monkeypatch.setattr(AcpProvider, "stream", stream)
        await client.post("/api/optimizer/optimize", json=body)
    assert sent == [CLAUDE]


@pytest.mark.asyncio
async def test_a_loops_wake_check_does_not_read_a_chat_that_stays(gateway, monkeypatch):
    async def read(_target, _since):
        return [{"role": "assistant", "content": "an old answer"}], 1, 1

    async def texts() -> tuple[list[str], int]:
        evidence, dropped = await collect_evidence([SLOT], read_session=read, cursors={})
        return [item["text"] for item in evidence], dropped

    monkeypatch.setattr(live, "snapshot", lambda: gateway.cfg)
    await gateway.message()
    assert await texts() == (["an old answer"], 0)
    await gateway.set_default(CLAUDE)
    assert await texts() == ([], 1)
