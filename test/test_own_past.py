"""An agent reads its own chat's past unasked: ``get_chat_session`` with the word ``this``.

Each test tries one way to make more of it: another chat's record, or an answer where a
person should be asked. The gate's ``own-past`` row judges the call, the dashboard's
``grant_answers.reads_own_past`` the chat and the turn, and the tool says whose record it is.
"""

from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer
from chat_runner_coverage_helpers import (
    _answer_card,
    _complete,
    _permission,
    _quiet_sel,
    _runner_state,
    _set_stream,
    _settle,
    _slot,
)
from chat_test_helpers import _make_app, _make_state
from test_gate_tiers import TIER_SCENARIOS, gate_world, judge_scenario  # noqa: F401
from test_get_chat_session_query import KEY, TOKEN, _ran, _store, _store_archived

from kiro_crew import mcp_core
from kiro_crew.dashboard import chat_runner
from kiro_crew.dashboard.grant_answers import reads_own_past
from kiro_crew.dashboard.state import _ChatSlot
from kiro_crew.hooks import TOOL_ALLOW, TOOL_AUTO_APPROVE, TOOL_DENY, HookManager
from kiro_crew.members import DM_SLOT_MODE
from kiro_crew.platform import governance_profiles
from kiro_crew.providers.base import EVENT_PERMISSION_REQUEST, LLMEvent
from kiro_crew.validation import GET_CHAT_SESSION_SCHEMA

OTHER = "dashboard_chat-other"
OWN_PAST = next(scenario for scenario in TIER_SCENARIOS if scenario.tier == "own-past")
ASKS = (TOOL_ALLOW, "")
UNASKED = (TOOL_AUTO_APPROVE, "own-past")


def _wrapped(tool: str, **beside: str) -> dict:
    """The own read as Kiro's tool search sends it, for *tool*."""
    call = {"tool_id": f"kirocrew-core::{tool}", "arguments": {"session_key": "this"}}
    return {**call, **beside}


@pytest.mark.usefixtures("gate_world")
class TestTheGatesRow:
    @staticmethod
    def _answer(*, surface: dict | None = None, config: dict | None = None, **changes) -> tuple:
        call = dataclasses.replace(OWN_PAST.call, **changes)
        scenario = OWN_PAST._replace(call=call, config=config or {})
        verdict = judge_scenario(scenario, **(surface or {}))
        return verdict.action, verdict.tier

    @pytest.mark.parametrize(
        "args",
        [
            {"session_key": "this", "max_messages": 200},
            {"session_key": "this", "crew": "", "all_workspaces": False, "query": None},
            {"session_key": "this", "query": "32 MB", "__tool_use_purpose": "find the rate"},
            _wrapped("get_chat_session"),
        ],
        ids=["narrowed", "empty defaults", "the harness's own note", "through tool search"],
    )
    def test_the_word_is_answered(self, args):
        assert self._answer(raw_params=args) == UNASKED

    @pytest.mark.parametrize(
        "args",
        [
            {"session_key": OTHER},
            {"session_key": KEY},
            {"session_key": "This"},
            {"session_key": "this "},
            {"session_key": ["this"]},
            {"session_key": f"this,{OTHER}"},
            {"query": "this"},
            None,
            '{"session_key": "this"}',
            _wrapped("search_chat_history"),
            _wrapped("get_chat_session", session_key=OTHER),
            {"session_key": "this", "tool_id": ""},
        ],
        ids=[
            "another chat",
            "its own key",
            "another case",
            "a space",
            "a list",
            "a second key",
            "no key",
            "no arguments",
            "arguments not parsed",
            "another tool through tool search",
            "a key beside the wrapped word",
            "a wrapper that names no tool",
        ],
    )
    def test_anything_but_the_word_asks(self, args):
        assert self._answer(raw_params=args, surface={"session_key": KEY}) == ASKS

    def test_only_arguments_that_narrow_the_read_pass(self):
        """An argument the tool gets later asks, until someone adds it to the row."""
        takes = {field.name for field in GET_CHAT_SESSION_SCHEMA.fields} | {"unknown"}
        passes = {
            name
            for name in takes
            if self._answer(raw_params={name: "x", "session_key": "this"}) == UNASKED
        }
        assert takes - passes == {"all_workspaces", "crew", "unknown"}

    @pytest.mark.parametrize(
        "change",
        [
            {"mcp_server": "notes"},
            {"mcp_tool": "search_chat_history"},
            {"identity_trusted": False},
            {"surface": {"app": "tunes"}},
            {"surface": {"own_past": False}},
            {"config": {"defer_reads_to_approver": True}},
            {"config": {"confirm_tools": ["@kirocrew-core/get_chat_session"]}},
            {"config": {"confirm_tools": ["Running: @kirocrew-core/get_chat_session"]}},
        ],
        ids=[
            "another server's tool",
            "another tool",
            "a name nobody proves",
            "an app",
            "a surface that does not vouch",
            "a session with its own approver",
            "a tool the person wants to be asked about",
            "the same, as its card names it",
        ],
    )
    def test_any_other_call_or_place_asks(self, change):
        assert self._answer(**change) == ASKS

    def test_a_deny_rule_still_refuses(self):
        config = {"auto_deny_tools": ["@kirocrew-core/get_chat_session"]}
        assert self._answer(config=config)[0] == TOOL_DENY

    def test_a_profile_that_speaks_of_the_tool_keeps_the_card(self, tmp_path):
        """Also where the profile permits the tool, and binds another surface."""
        profile = {
            "name": "cron",
            "bind": {"type": "surface", "id": "cron"},
            "mcp": {"mode": "allow", "allow": ["@kirocrew-core"]},
        }
        (tmp_path / "profiles" / "cron.json").write_text(json.dumps(profile))
        governance_profiles.reset_store()
        assert self._answer() == ASKS


class TestTheChatAndTheTurn:
    @staticmethod
    def _parts() -> dict[str, object]:
        """A chat of the owner's, a turn its crew opened, and the agent's own request."""
        slot = _ChatSlot("chat-own")
        slot._turn_mode_opener = True
        return {
            "slot": slot,
            "turn": SimpleNamespace(_card_origin=False, _kas_wake=False),
            "event": LLMEvent(
                kind=EVENT_PERMISSION_REQUEST, child_calls_marked=True, raw_params_trusted=True
            ),
        }

    def test_the_owners_chat_reads_its_past(self):
        assert reads_own_past(**self._parts()) is True

    @pytest.mark.parametrize(
        ("part", "mark", "value"),
        [
            ("slot", "memory_mode", "incognito"),
            ("slot", "memory_mode", "temporary"),
            ("slot", "_app", "tunes"),
            ("slot", "_origin", "app"),
            ("slot", "_origin", "cron"),
            ("slot", "_origin", "system"),
            ("slot", "linked_session_key", "cron:job-1"),
            ("slot", "channel_origin", True),
            ("slot", "_channel_runtime_origin", True),
            ("slot", "_slack_linked", True),
            ("slot", "mode", DM_SLOT_MODE),
            ("slot", "_turn_mode_opener", False),
            ("slot", "_turn_foreign_steered", True),
            ("slot", "_turn_channel_origin", True),
            ("slot", "_turn_channel_narrowed", True),
            ("slot", "_turn_run_from_channel", True),
            ("turn", "_card_origin", True),
            ("event", "sub_session_id", "child-1"),
            ("event", "native_child_call", True),
            ("event", "child_calls_marked", False),
            ("event", "raw_params_trusted", False),
        ],
    )
    def test_one_mark_is_enough_to_ask(self, part, mark, value):
        parts = self._parts()
        setattr(parts[part], mark, value)
        assert reads_own_past(**parts) is False

    def test_a_jobs_wake_an_outside_turn_may_stand_behind_asks(self):
        parts = self._parts()
        parts["turn"]._kas_wake = True
        assert reads_own_past(**parts) is True
        parts["slot"]._wake_card_wrote = True
        assert reads_own_past(**parts) is False

    @pytest.mark.parametrize("shared", [False, True])
    def test_a_chat_a_teammate_may_have_written_in_asks(self, monkeypatch, shared):
        """A chat restored after a restart starts with this mark."""
        monkeypatch.setattr("kiro_crew.shared_crew.preview.preview_enabled", lambda: shared)
        parts = self._parts()
        parts["slot"]._others_wrote = True
        assert reads_own_past(**parts) is not shared

    @pytest.mark.asyncio
    async def test_a_fork_of_such_a_chat_asks_too(self, tmp_path, monkeypatch):
        """The teammate's messages are among the rows the fork copies."""
        monkeypatch.setattr("kiro_crew.dashboard.state.config_dir", lambda: tmp_path)
        monkeypatch.setattr("kiro_crew.shared_crew.preview.preview_enabled", lambda: True)
        state = _make_state(tmp_path)
        parent = state.get_or_create_slot("parent")
        parent.append("user", "a teammate's words", "msg msg-u")
        parent._others_wrote = True
        async with TestClient(TestServer(_make_app(state))) as client:
            answer = await client.post("/api/chat/slots/parent/fork", json={})
            fork = state._slots[(await answer.json())["key"]]
        fork._turn_mode_opener = True
        assert reads_own_past(**{**self._parts(), "slot": fork}) is False


def _read(**args: object) -> str:
    return mcp_core._call_tool("get_chat_session", {"session_key": "this", **args})


def _all_reads() -> str:
    """What the word shows each way: the messages, a search and a tool call's output."""
    calls = ({}, {"query": "walrus"}, {"tool_call_id": "call_own"}, {"tool_call_id": "call_other"})
    return "\n".join(_read(**args) for args in calls)


class TestWhoseRecordTheToolReads:
    @pytest.fixture(autouse=True)
    def chats(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """The asking chat, which knows of an apricot, and another, which knows of a zebra."""
        monkeypatch.setenv("KIROCREW_HOME", str(tmp_path))
        monkeypatch.setenv("KIROCREW_SESSION_KEY", KEY.replace("_", ":", 1))
        folder = tmp_path / "sessions"
        folder.mkdir()
        self._fill(folder)
        return folder

    @staticmethod
    def _fill(folder: Path, own: dict | None = None, other: dict | None = None) -> None:
        for key, call, fruit, meta in (
            (KEY, "call_own", "apricot", own),
            (OTHER, "call_other", "zebra", other),
        ):
            said = {"role": "user", "content": f"about the {fruit}"}
            _store(folder, said, _ran(call, f"walrus and {fruit}"), key=key, **(meta or {}))

    def test_the_chat_that_asks(self):
        shown = _all_reads()
        assert "about the apricot" in shown and "walrus and apricot" in shown
        assert "zebra" not in shown
        assert "`this`" in shown and KEY not in shown  # the word again, for the next call

    def test_the_gateways_key_alone_says_which(self, monkeypatch):
        monkeypatch.setenv("KIROCREW_SESSION_KEY", OTHER.replace("_", ":", 1))
        shown = _all_reads()
        assert "about the zebra" in shown and "apricot" not in shown

    @pytest.mark.parametrize(
        "tie",
        [
            {"own": {"continues_from": OTHER, "continued_from": OTHER}},
            {"own": {"forked_from": OTHER}},
            {"own": {"title": OTHER}, "other": {"title": "this"}},
            {"other": {"workspace": "beta", "linked_session_key": KEY}},
        ],
        ids=["continues from", "a fork", "a rename", "bound to this chat"],
    )
    def test_a_related_chat_is_not_read(self, chats, tie):
        self._fill(chats, **tie)
        shown = _all_reads()
        assert "about the apricot" in shown and "about the zebra" not in shown
        assert "walrus and apricot" in shown and "walrus and zebra" not in shown

    def test_an_earlier_transcript_of_the_tab_is_not_read(self, chats):
        """The word means one transcript, the one the chat writes now."""
        self._fill(chats, own={"tab_id": "tab-1"}, other={"tab_id": "tab-1"})
        shown = _all_reads()
        assert "walrus and apricot" in shown and "zebra" not in shown

    def test_a_chat_named_with_the_word_is_not_meant(self, chats):
        (chats / "this.jsonl").write_bytes((chats / f"{OTHER}.jsonl").read_bytes())
        shown = _all_reads()
        assert "about the apricot" in shown and "zebra" not in shown

    @pytest.mark.parametrize("link", [os.symlink, os.link], ids=["symbolic", "hard"])
    @pytest.mark.parametrize("part", ["file", "archive"])
    def test_a_link_in_place_of_a_file_is_not_read(self, chats, monkeypatch, link, part):
        rows = []
        recorder = SimpleNamespace(log_tool_invocation=lambda **row: rows.append(row["outcome"]))
        _store_archived(chats, monkeypatch)
        assert "later row" in _read()
        archived = min((chats / "archive").glob("*.jsonl"))
        replaced = archived if part == "archive" else chats / f"{KEY}.jsonl"
        replaced.unlink()
        link(chats / f"{OTHER}.jsonl", replaced)
        monkeypatch.setattr(mcp_core, "sel", lambda: recorder)
        shown = _all_reads()
        assert "zebra" not in shown and shown.count("is a link or cannot be checked") == 4
        assert rows == ["refused_linked_file"] * 4

    def test_a_file_that_cannot_be_checked_is_not_read(self, monkeypatch):
        monkeypatch.setattr(
            "kiro_crew.mcp_tools.sessions.rotated_segment_paths",
            lambda folder, _key: [folder / "archive" / "gone.jsonl"],
        )
        assert "is a link or cannot be checked" in _read()

    def test_no_other_gateway_is_asked(self):
        for args in ({}, {"query": "walrus"}):
            assert "call it without crew" in _read(crew="desk", **args)

    def test_a_private_chat_is_refused_as_ever(self, chats):
        self._fill(chats, own={"memory_mode": "incognito"})
        shown = _all_reads()
        assert shown.count("is private") == 4 and "apricot" not in shown

    def test_a_secret_is_masked_as_ever(self, chats):
        said = {"role": "user", "content": f"the key is {TOKEN}"}
        _store(chats, said, _ran("call_own", f"walrus {TOKEN}"))
        shown = _all_reads()
        assert "the key is" in shown and TOKEN[8:20] not in shown

    def test_a_chat_with_no_record_yet_has_nothing_to_read(self, chats):
        (chats / f"{KEY}.jsonl").unlink()
        assert _read().startswith("No conversation found")


class TestAWholeTurnOnNormal:
    @staticmethod
    async def _cards(tmp_path: Path, key: str, *, card_origin: bool = False, **marks) -> int:
        """How many cards a turn shows for one read of *key*; without one it is approved."""
        context = MagicMock(hooks=HookManager())
        context.build_message.return_value = ("hello", None)
        state, client = _runner_state(tmp_path, context_builder=context)
        slot = _slot()
        slot._empty_response_retries = 2
        state.push_slots_update.side_effect = lambda: _answer_card(slot, "rejected")
        args = {"session_key": key}
        request = _permission(
            title="Running: @kirocrew-core/get_chat_session",
            tool_input=json.dumps(args),
            tool_kind="",
            is_shell=False,
            tool_name="get_chat_session",
            mcp_server_name="kirocrew-core",
            raw_tool_params=args,
            mcp_identity_trusted=True,
        )
        marks = {"child_calls_marked": True, "raw_params_trusted": True, **marks}
        _set_stream(client, [dataclasses.replace(request, **marks), _complete()])
        with _quiet_sel():
            await chat_runner._run_chat(
                state,
                slot,
                "hello",
                _directive_user_origin=True,
                _directive_owner_origin=True,
                _card_origin=card_origin,
            )
        await _settle(slot)
        cards = sum(row.get("role") == "permission" for row in slot.messages)
        assert client.approve_tool.await_count == (0 if cards else 1)
        return cards

    @pytest.mark.asyncio
    async def test_its_own_past_shows_no_card(self, tmp_path):
        assert await self._cards(tmp_path, "this") == 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("key", [OTHER, "dashboard_chat-cov-1"], ids=["another", "its own"])
    async def test_a_key_shows_one(self, tmp_path, key):
        assert await self._cards(tmp_path, key) == 1

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "mark",
        [
            {"card_origin": True},
            {"sub_session_id": "child-1"},
            {"native_child_call": True},
            {"child_calls_marked": False},
            {"raw_params_trusted": False},
        ],
        ids=[
            "a page's words",
            "a sub-agent",
            "a sub-agent in the same session",
            "a harness that marks no sub-agent, as codex",
            "arguments the harness did not state",
        ],
    )
    async def test_the_word_shows_one_too(self, tmp_path, mark):
        assert await self._cards(tmp_path, "this", **mark) == 1
