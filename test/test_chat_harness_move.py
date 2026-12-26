"""The owner moves an old chat to the default harness and back, and what runs beside the chat.

The dashboard's own handlers answer on a real ``DashboardState``. A chat's record is written the
way its last finished answer writes it: by Kiro Agent, before Claude Code became the default.
"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from channel_turn_fakes import FakeSessions, RecordingRenderer
from channel_turns_helpers import _answer, _turns
from chat_merge_back_helpers import _client as _merge_client
from chat_merge_back_helpers import _draft, chats_fixture, model_fixture  # noqa: F401
from chat_test_helpers import (
    _make_app,
    _make_state,
    pin_harness_choice,
    stub_readonly_spec_publisher,
)
from conftest_slack import MockSlackClient
from shared_crew_host_isolation import host_isolation  # noqa: F401
from shared_crew_speaker_helpers import BOB, OWNER
from slack_handler_helpers import FakeSessionManager
from test_rerun_readiness_scope import _EDIT_RESEND, _REGENERATE, _REWIND, _post

from kiro_crew import chat_harness
from kiro_crew.agent_sdk import backend_install, backends, background_tasks
from kiro_crew.config import KiroCrewConfig, live
from kiro_crew.dashboard import chat_harness_move, mode_scope
from kiro_crew.dashboard.chat_api.slot_effort import api_chat_slot_selection_capabilities
from kiro_crew.dashboard.chat_handlers import api_chat_slot_summary_generate
from kiro_crew.dashboard.chat_harness_move import api_chat_harness_move
from kiro_crew.dashboard.chat_turn.recovery import _is_start_failure, _terminal_error_meta
from kiro_crew.dashboard.chat_utils import effective_session_key
from kiro_crew.dashboard.handlers import agent_catalog, side
from kiro_crew.dashboard.instance_pane_marker import PANE_RELAY_MARKER
from kiro_crew.dashboard.messaging_api.spawn import _inherited_backend_name
from kiro_crew.dashboard.side_state import SideState
from kiro_crew.messaging.dispatch_contract import Verdict
from kiro_crew.messaging.link import ChannelLink
from kiro_crew.session_map import SessionMap
from kiro_crew.shared_crew.contracts import MESSAGE_AUTHOR_META_KEY
from kiro_crew.slack.handler import handle_message
from kiro_crew.slack.transport_dispatch import _transport_error_text
from kiro_crew.subagent import SubagentInfo, SubagentManager
from kiro_crew.telegram.transport_dispatch import _user_safe_failure_reason
from kiro_crew.testing.wait import finished

KAS, CLAUDE, CODEX = (
    backends.ACP_BACKEND_KAS,
    backends.ACP_BACKEND_CLAUDE,
    backends.ACP_BACKEND_CODEX,
)
SLOT = "s1"
CHAT = f"dashboard:{SLOT}"
THREAD = "slack:1700000000.000100"
MOVE = {"slot": SLOT, "to": "claude"}
STAY = {"slot": SLOT, "stay": True}
OLD_CHAT = {"harness": "kas", "default": "claude"}
HOST = {"app": "", "user": "local-app"}

pytestmark = pytest.mark.usefixtures("host_isolation")


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(backends, "selectable_backends", lambda: frozenset({KAS, CLAUDE, CODEX}))
    state = _make_state(tmp_path)
    pin_harness_choice(acp_backend=CLAUDE)
    state.sessions._cfg = cfg = KiroCrewConfig.load()
    monkeypatch.setattr(live, "snapshot", lambda: cfg)
    monkeypatch.setattr(state, "push_slots_update", MagicMock())
    chat_harness.load(SessionMap(), state.conversation_log)
    yield state
    backend_install.clear_probe_cache()


def _old_chat(state, name: str = SLOT, harness: str = KAS, **fields):
    slot = state.get_or_create_slot(name, **fields)
    slot.append("user", "an old question")
    slot.append("assistant", "an old answer")
    slot.drain()
    chat_harness.note_answer(effective_session_key(slot), harness, harness)
    state.push_slots_update.reset_mock()
    return slot


@pytest.fixture
def chat(state):
    return _old_chat(state)


def _row(state, name: str = SLOT) -> dict | None:
    """What the page reads about the chat's harness."""
    return next(row for row in state.serialize_slots() if row["key"] == name).get("stays_on")


@asynccontextmanager
async def _client(state, claims=None):
    """The dashboard's client. *claims* are what the sign-in puts on its requests."""

    @web.middleware
    async def signed_in(request, handler):
        for name, value in (HOST if claims is None else claims).items():
            request[name] = value
        return await handler(request)

    app = web.Application(middlewares=[signed_in])
    app["state"] = state
    app.router.add_post("/api/chat/harness-move", api_chat_harness_move)
    async with TestClient(TestServer(app)) as client:
        yield client


async def _press(state, body, *, claims=None, headers=None) -> tuple[int, dict]:
    async with _client(state, claims) as client:
        response = await client.post("/api/chat/harness-move", json=body, headers=headers)
        return response.status, await response.json()


# ── the press ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_the_press_moves_the_chat_and_its_twin_takes_that_back(state, chat):
    assert _row(state) == OLD_CHAT

    assert await _press(state, MOVE) == (200, {"ok": True, "moved": 1})
    assert _row(state) == {**OLD_CHAT, "moving": True}
    assert chat_harness.stays_on(CHAT, CLAUDE) is None
    state.push_slots_update.assert_called_once()

    assert await _press(state, STAY) == (200, {"ok": True, "moved": 0})
    assert _row(state) == OLD_CHAT
    assert chat_harness.stays_on(CHAT, CLAUDE) == KAS

    # An answer that was running when the owner pressed "Stay" does not move the chat.
    chat_harness.note_answer(CHAT, CLAUDE, CLAUDE)
    assert _row(state) == OLD_CHAT

    await _press(state, MOVE)
    chat_harness.note_answer(CHAT, CLAUDE, CLAUDE)
    assert _row(state) is None


@pytest.mark.asyncio
async def test_a_chat_of_the_default_has_nothing_to_say_and_nothing_to_move(state):
    _old_chat(state, harness=CLAUDE)
    assert _row(state) is None
    assert await _press(state, MOVE) == (200, {"ok": True, "moved": 0})
    state.push_slots_update.assert_not_called()


@pytest.mark.asyncio
async def test_a_jobs_chat_moves_from_its_tab(state):
    job = _old_chat(state, "cron-0a1b2c3d", linked_session_key="cron:0a1b2c3d")
    assert _row(state, job.key) == OLD_CHAT
    assert (await _press(state, {**MOVE, "slot": job.key}))[1]["moved"] == 1
    assert chat_harness.stays_on("cron:0a1b2c3d", CLAUDE) is None


_NOBODY_ELSE = {
    "an-app": {"app": "notes", "user": "local-app"},
    "a-program-of-this-gateway": {"user": "local-app"},
    "somebody-else": {"app": "", "user": "bob@example.com"},
    "not-signed-in": {},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [MOVE, STAY], ids=["move", "stay"])
@pytest.mark.parametrize("claims", _NOBODY_ELSE.values(), ids=_NOBODY_ELSE)
async def test_only_the_machines_owner_may_press(state, chat, claims, body):
    status, answer = await _press(state, body, claims=claims)
    assert (status, answer["code"]) == (403, "owner_only")
    assert _row(state) == OLD_CHAT


@pytest.mark.asyncio
async def test_the_owner_may_not_press_through_another_computers_window(state, chat):
    status, answer = await _press(state, MOVE, headers={PANE_RELAY_MARKER: "1"})
    assert (status, answer["code"]) == (403, "owner_only")
    assert _row(state) == OLD_CHAT


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({**MOVE, "to": "codex"}, 409, "default_harness_changed"),
        ({"slot": SLOT}, 409, "default_harness_changed"),
        ({**MOVE, "slot": "gone"}, 404, "slot_not_found"),
        ({**MOVE, "slot": [SLOT]}, 404, "slot_not_found"),
        ([SLOT], 400, None),
    ],
    ids=[
        "a-page-that-is-behind",
        "no-default-named",
        "no-such-chat",
        "not-a-name",
        "not-an-object",
    ],
)
async def test_a_press_that_names_no_chat_or_another_default_moves_nothing(
    state, chat, body, status, code
):
    got, answer = await _press(state, body)
    assert got == status
    assert code is None or answer["code"] == code
    assert _row(state) == OLD_CHAT


def _wrote(slot, author) -> None:
    slot.append("user", "hello", meta={MESSAGE_AUTHOR_META_KEY: author.to_public_dict()})


@pytest.mark.asyncio
async def test_a_chat_other_people_wrote_in_does_not_move(state, chat):
    _wrote(chat, OWNER)
    assert _row(state) == OLD_CHAT
    _wrote(chat, BOB)
    assert _row(state) == {**OLD_CHAT, "blocked": "people"}

    status, answer = await _press(state, MOVE)

    assert (status, answer["code"]) == (409, "chat_move_not_offered")
    assert chat_harness.stays_on(CHAT, CLAUDE) == KAS


@pytest.mark.asyncio
async def test_the_messages_decide_when_the_list_of_people_is_behind(state, chat, monkeypatch):
    monkeypatch.setattr(chat_harness_move, "_others_took_part", lambda _state, _slot: False)
    _wrote(chat, BOB)
    assert (await _press(state, MOVE))[1]["code"] == "chat_move_not_offered"


@pytest.mark.asyncio
async def test_a_restored_chats_messages_are_read_off_the_event_loop(state, chat):
    readers: list[int] = []

    class Pending:
        """The messages of a chat that a restart restored as a row of the list."""

        def read(self, _slot):
            readers.append(threading.get_ident())
            return [], []

        def __call__(self, slot, *_read) -> None:
            _wrote(slot, BOB)

    chat._lazy_window = Pending()
    assert (await _press(state, MOVE))[1]["code"] == "chat_move_not_offered"
    assert readers and threading.get_ident() not in readers


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["its-own-thread", "slack-link", "mirror"])
async def test_a_chat_a_chat_app_is_linked_to_does_not_move(state, how):
    name, fields = SLOT, {}
    if how == "its-own-thread":
        name, key = "slack_1700000000.000100", "slack:1700000000.000100"
        fields = {"linked_session_key": key, "channel_origin": True}
    slot = _old_chat(state, name, **fields)
    if how == "slack-link":
        state.sessions.set_slack_link(CHAT, "1700000000.000100", "C1")
    elif how == "mirror":
        state.sessions.set_mirror_link(CHAT, ChannelLink("discord", channel_id="7"))

    assert _row(state, slot.key) == {**OLD_CHAT, "blocked": "channel"}
    assert (await _press(state, {**MOVE, "slot": name}))[1]["code"] == "chat_move_not_offered"


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [MOVE, STAY], ids=["move", "stay"])
@pytest.mark.parametrize("what", ["sub-agent", "background-command"])
async def test_work_in_the_chat_is_not_ended_by_a_press(state, chat, monkeypatch, what, body):
    if what == "sub-agent":
        attached = AsyncMock(return_value=True)
        monkeypatch.setattr(chat_harness_move, "subagents_attached_async", attached)
    else:
        monkeypatch.setattr(background_tasks, "provider_session", lambda _provider: ("sid-1", KAS))
        monkeypatch.setattr(background_tasks.STORE, "running", lambda sid: ["a build", sid])

    status, answer = await _press(state, body)

    assert (status, answer["code"]) == (409, "chat_work_running")
    assert _row(state) == OLD_CHAT


@pytest.mark.asyncio
async def test_a_running_answer_does_not_hold_the_press(state, chat, monkeypatch):
    monkeypatch.setattr(type(chat), "running", property(lambda _slot: True))
    assert (await _press(state, MOVE))[0] == 200


# ── a harness that can't start ──────────────────────────────────────────────


def _gone(monkeypatch, backend: str = KAS) -> list[str]:
    """Take *backend* off this computer; the list grows with every install check."""
    checks: list[str] = []

    def probe() -> backend_install.BackendInstallState:
        checks.append(backend)
        return backend_install.BackendInstallState(backend, backend, backend_install.MISSING)

    monkeypatch.setitem(backend_install._PROBES, backend, probe)
    backend_install.clear_probe_cache()
    return checks


def _refusal(key: str = CHAT) -> chat_harness.ChatHarnessUnavailable:
    return chat_harness.ChatHarnessUnavailable(key, KAS, CLAUDE, chat_harness.NOT_INSTALLED)


def test_the_error_row_names_both_harnesses_and_the_reason():
    assert _terminal_error_meta(_refusal()) == {
        "notice": "chat_harness_unavailable",
        "notice_args": {"harness": "kas", "default": "claude", "reason": "not_installed"},
    }
    # A loop in the chat counts it as a start that failed, not as a turn that did.
    assert _is_start_failure(_refusal())


def test_a_chat_app_shows_the_refusal_in_its_own_words():
    refused, renderer = _refusal(THREAD), RecordingRenderer()
    sessions = FakeSessions(acquire_raises=refused)
    assert _answer(_turns(sessions), renderer=renderer).verdict is Verdict.HARNESS_REFUSED
    assert renderer.shown == [str(refused)]
    assert "Start a new conversation to go on with Claude Code." in str(refused)
    assert _transport_error_text(refused) == str(refused)
    assert _user_safe_failure_reason(refused) == f"⚠️ {refused}"


@pytest.mark.asyncio
async def test_slacks_own_handler_shows_the_refusal_in_its_own_words(monkeypatch):
    refused, slack, sessions = _refusal(THREAD), MockSlackClient(), FakeSessionManager()
    monkeypatch.setattr(sessions, "get_or_create", AsyncMock(side_effect=refused))
    turn = handle_message(slack, sessions, "C1", "go on", None, "msg1", "U1")
    await finished(turn, "the refused message")
    assert any(str(refused) in str(action[1].get("text")) for action in slack.actions)


@pytest.mark.asyncio
async def test_a_side_chat_shows_the_refusal_in_its_own_words(state, chat, monkeypatch):
    refused = _refusal()
    said: list[str] = []
    monkeypatch.setattr(
        side, "broadcast_side_result", lambda _state, **row: said.append(row["content"])
    )
    stub_readonly_spec_publisher(monkeypatch)
    state.sessions.get_or_create = AsyncMock(side_effect=refused)
    chat._side = SideState()
    chat._side.last_run_id = "run-1"

    await side._run_side_turn(state, chat, "run-1", "why?", is_first_turn=True)

    assert said[-1] == str(refused)


@pytest.mark.asyncio
@pytest.mark.parametrize(("route", "body"), [_EDIT_RESEND, _REWIND])
async def test_an_edit_is_refused_before_it_cuts_old_messages(
    state, chat, monkeypatch, route, body
):
    checks = _gone(monkeypatch)
    before = list(chat.messages)

    status, answer = await _post(state, route, body)

    assert (status, answer["code"]) == (503, "chat_harness_unavailable")
    assert "This chat runs on Kiro Agent, which isn't installed" in answer["error"]
    assert chat.messages == before and checks
    state.sessions.discard_conversation.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_regenerate_on_a_running_program_asks_no_install_check(state, monkeypatch):
    _old_chat(state, harness=CODEX)
    checks = _gone(monkeypatch, CODEX)
    route, body = _REGENERATE
    assert (await _post(state, route, body))[0] == 200
    assert checks == []


@pytest.mark.asyncio
async def test_a_chat_that_cannot_start_does_not_end_approve_for_me_for_the_others(
    state, chat, monkeypatch
):
    from kiro_crew.agent_sdk import kas_approve_for_me
    from kiro_crew.dashboard import approve_for_me

    monkeypatch.setattr(kas_approve_for_me, "engine_supported", lambda: True)
    monkeypatch.setattr(approve_for_me, "approve_for_me_permitted", lambda: True)
    monkeypatch.setattr(approve_for_me, "offered_on", lambda *_a: True)
    assert await mode_scope.approve_for_me_eligible(state, chat) is True
    _gone(monkeypatch)
    chat_harness.refresh_install_check(CHAT, state.sessions._cfg)
    assert await mode_scope.approve_for_me_eligible(state, chat) is False


# ── what runs beside the chat ───────────────────────────────────────────────


def test_a_sub_agent_starts_on_the_chats_harness(state, chat):
    assert _inherited_backend_name(CHAT, member=False) == "kas"
    assert _inherited_backend_name(CHAT, member=True) == ""
    chat_harness.follow_default(CHAT, CLAUDE)
    assert _inherited_backend_name(CHAT, member=False) == ""


@pytest.mark.parametrize(("backend", "shares"), [(KAS, True), (CODEX, False), (None, True)])
def test_only_a_sub_agent_on_the_chats_harness_shares_its_program(state, chat, backend, shares):
    state.sessions.is_session_sharing_eligible = lambda _parent: True
    manager = SubagentManager(sessions=state.sessions, ctx_builder=MagicMock())
    info = SubagentInfo(id="a1", task="x", parent_session_key=CHAT, backend=backend)
    assert manager._should_use_session_sharing(info) is shares


@pytest.mark.asyncio
async def test_the_model_menu_offers_the_chats_own_models(state, chat):
    app = _make_app(state)
    app.router.add_get(
        "/api/chat/slots/{slot}/selection-capabilities", api_chat_slot_selection_capabilities
    )
    path = f"/api/chat/slots/{SLOT}/selection-capabilities"
    async with TestClient(TestServer(app)) as client:
        assert (await (await client.get(path)).json())["models_backend"] == "kas"
        chat_harness.follow_default(CHAT, CLAUDE)
        assert "models_backend" not in await (await client.get(path)).json()


def test_the_agent_menu_names_the_chats_harness(state, chat):
    cfg = state.sessions._cfg
    assert agent_catalog._session_backend(cfg, CHAT) == "kas"
    assert agent_catalog._session_backend(cfg, "") == "claude"


@pytest.mark.asyncio
async def test_the_side_chat_footer_speaks_of_the_chat_it_stands_in(state, chat, monkeypatch):
    monkeypatch.setattr(side, "claude_adapter_honours_session_options", lambda: False)
    app = _make_app(state)
    app.router.add_get("/api/chat/side/tools", side.api_side_tools)
    async with TestClient(TestServer(app)) as client:

        async def outdated(query: str) -> bool:
            answer = await (await client.get(f"/api/chat/side/tools{query}")).json()
            return bool(answer["claude_adapter_outdated"])

        assert await outdated("") is True
        assert await outdated(f"?slot={SLOT}") is False


@pytest.mark.asyncio
async def test_a_summary_that_is_asked_for_says_why_there_is_none(state, chat, monkeypatch):
    cfg = state.sessions._cfg
    cfg.session_summary.enabled = True
    monkeypatch.setattr(KiroCrewConfig, "load", classmethod(lambda _cls: cfg))
    app = _make_app(state)
    app.router.add_post("/api/chat/slots/{slot}/summary", api_chat_slot_summary_generate)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(f"/api/chat/slots/{SLOT}/summary")
        assert (response.status, (await response.json())["code"]) == (409, "summary_other_harness")


@pytest.mark.asyncio
@pytest.mark.parametrize("moves", [False, True], ids=["stays", "moves"])
async def test_the_note_of_a_fork_that_stays_is_left_to_the_person(
    chats, model, monkeypatch, moves
):
    from kiro_crew.dashboard import chat_merge_back

    cfg = KiroCrewConfig()
    cfg.agent.acp_backend = CLAUDE
    monkeypatch.setattr(chat_merge_back, "KiroCrewConfig", SimpleNamespace(load=lambda: cfg))
    chat_harness.load(SessionMap(), chats.state.conversation_log)
    chat_harness.note_answer("dashboard:fork", KAS, KAS)
    chat_harness.follow_default("dashboard:fork", CLAUDE)
    if moves:
        chat_harness.note_answer("dashboard:fork", CLAUDE, CLAUDE)

    async with _merge_client(chats.state) as client:
        status, draft = await _draft(client)

    assert status == 200, draft
    assert bool(model.calls) is bool(draft["summary"]) is moves
