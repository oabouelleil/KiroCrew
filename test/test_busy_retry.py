"""A chat that a busy service stopped tries again by itself, up to three times in 45 minutes.

A turn whose quick retries are spent on a passing fault ends on a plain error card. With
``agent.busy_retry_enabled`` on, the card holds one wait and the chat tries again about 5,
15 and 40 minutes after the first stop. Pinned here, each through whole turns against an
invented provider and a clock the test moves:

* the same message goes out again only when no attempt of it can have reached the harness;
  every other try sends the recovery text, which says to check the state first;
* three tries, then none, with one bell; an answer, a message or Resume counts from one again;
* a message, Cancel, a Stop, a closed chat, another harness, a pause or the setting turned
  off starts nothing;
* a try has no person's authority and never costs the chat its session;
* one chat of a provider limit tries first, and the others follow or wait with it;
* limits, sign-ins, refused models, apps, API requests, loops and chat apps are as before.
"""

from __future__ import annotations

import asyncio
import random
from types import SimpleNamespace
from typing import Any, Callable
from unittest.mock import AsyncMock, MagicMock

import pytest
from config_loader_helpers import _load_from_dict
from test_dashboard_chat import TestRunChatTransientRetry as _TransientSuite
from test_usage_limit_continue_at import TestTheRoutes as _LimitRoutes

from kiro_crew import crew_pause
from kiro_crew.dashboard import busy_retry, chat_runner, limit_continue
from kiro_crew.dashboard.chat_utils_injected_rows import (
    _BUSY_SERVICE_RECOVER_MSG,
    _SYNTHETIC_RECOVERY_MSGS,
)
from kiro_crew.dashboard.deny_override import turn_is_owners
from kiro_crew.dashboard.recovery_replays import ReplayFamily
from kiro_crew.providers.base import (
    EVENT_COMPLETE,
    EVENT_PERMISSION_REQUEST,
    EVENT_TEXT_CHUNK,
    EVENT_THINKING_CHUNK,
    EVENT_TOOL_CALL,
    LLMEvent,
)
from kiro_crew.testing.clock import ManualClock
from kiro_crew.testing.wait import await_until

START = 1_800_000_000
MINUTE = 60
_route = _LimitRoutes._call
_REAL_ENABLED = busy_retry.enabled
#: The recovery text as the harness gets it: the prompt drops the bracketed first line.
_RECOVERY = _BUSY_SERVICE_RECOVER_MSG.partition("\n")[2]
_CHECK_FIRST = "check the current state (files, commands, external systems) before repeating"

_THROTTLE = {
    "code": -32603,
    "message": "Prompt failed",
    "data": {
        "message": "Too many requests, please wait before trying again.",
        "errorType": "ClientThrottleError",
        "retryErrorType": "THROTTLING",
    },
}
_PER_USER = {
    "code": -32603,
    "message": "You're sending requests faster than your rate limit allows.",
    "data": {
        "errorType": "ClientThrottleError",
        "throttleReason": "USER_REQUEST_RATE_EXCEEDED",
        "retryErrorType": "THROTTLING",
    },
}
_SERVER_ERROR = {"code": -32603, "message": "Internal error: API Error: Internal server error"}
_SIGN_IN = {"code": -32603, "message": "Prompt failed", "data": "HTTP 401: rate limit"}
_REFUSED_MODEL = {
    "code": -32603,
    "message": "Prompt failed",
    "data": "The model 'claude-test-model' is not available right now.",
}
_PLAN_LIMIT = {
    "code": -32603,
    "message": "Prompt failed",
    "data": "You've hit your session limit · resets in 2 hours",
}
_SPENT_QUOTA = {
    "code": -32003,
    "message": "You're out of usage credits",
    "data": {"poolId": "extra_usage", "errorKind": "rate_limit"},
}
_FINAL_ERROR = {"code": -32603, "message": "Prompt failed", "data": "HTTP 402: payment required"}


def _error(frame: dict) -> BaseException:
    from kiro_crew.acp.client import AcpError, _raise_acp_error

    try:
        _raise_acp_error(frame)
    except AcpError as exc:
        return exc
    raise AssertionError("the frame raised nothing")


def _lost_connection() -> BaseException:
    from kiro_crew.acp.client import AcpError

    return AcpError("Prompt error: {'message': 'Internal error: stream error'}", transient=True)


class _Service:
    """An invented provider: each prompt takes the next step of *script*; the last repeats.

    A step is an error to raise, a text to stream before it, or both; no error answers.
    """

    def __init__(self, *script: tuple[str, BaseException | None]) -> None:
        self.script = list(script)
        self.prompts: list[str] = []
        self.owners_turn: list[bool] = []
        self.slot: Callable[[], Any] = lambda: None
        self.meanwhile: Callable[[], None] = lambda: None

    async def stream(self, prompt):
        self.prompts.append(str(prompt))
        self.owners_turn.append(turn_is_owners(self.slot()))
        text, error = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        self.meanwhile()
        if text:
            yield LLMEvent(kind=EVENT_TEXT_CHUNK, text=text)
        if error is not None:
            raise error
        yield LLMEvent(kind=EVENT_COMPLETE)


BUSY = ("", _error(_THROTTLE))
WORDS_THEN_BUSY = ("some work", _error(_THROTTLE))
ANSWER = ("all done", None)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """A hand-moved clock, no quick retries and the setting on; no wait outlives its test."""
    clock = ManualClock(START)
    for module in (limit_continue, busy_retry):
        clock.install(monkeypatch, module)
    monkeypatch.setattr(busy_retry, "enabled", lambda: True)
    monkeypatch.setattr(busy_retry, "_SPREAD_RNG", random.Random(7))
    monkeypatch.setattr(chat_runner, "TRANSIENT_RETRIES", 0)
    monkeypatch.setattr(chat_runner, "_agent_fallback_chain", lambda: ())
    monkeypatch.setattr(chat_runner, "_recovery_delay", AsyncMock())
    monkeypatch.setattr(
        "kiro_crew.dashboard.chat_handlers._subagents_attached_response",
        AsyncMock(return_value=None),
    )
    yield clock
    for key in list(limit_continue._ARMED):
        limit_continue.cancel(key)
    limit_continue._STARTED.clear()
    busy_retry._FIRST.clear()


class _Chats:
    """Real chats on one invented provider, with what the bell rang."""

    def __init__(self, tmp_path, monkeypatch, service: _Service) -> None:
        self.state = _TransientSuite._make_state(tmp_path, monkeypatch)
        self.client = _TransientSuite._client(service.stream)
        _TransientSuite._wire_sessions(self.state, self.client)
        self.state.sessions.allocation_requested_model = MagicMock(return_value="model-a")
        self.service = service
        service.slot = self.slot
        self.bells: list[str] = []
        monkeypatch.setattr(
            chat_runner, "_notify_turn_died", lambda turn, _note: self.bells.append(turn.slot.key)
        )

    def slot(self, key: str = "s1"):
        slot = self.state.get_or_create_slot(key)
        slot._titled = True
        return slot

    async def say(self, text: str = "hello", key: str = "s1", **kwargs):
        slot = self.slot(key)
        kwargs = {"_directive_user_origin": True, **kwargs}
        slot.append("user", text, "msg msg-u", meta=kwargs.pop("row_meta", None))
        await chat_runner._run_chat(self.state, slot, text, **kwargs)
        await _TransientSuite._drain_bg(self.state)
        return slot

    async def wake(self, key: str = "s1") -> None:
        """The wait's timer runs out: whatever it starts runs to its end."""
        armed = limit_continue._ARMED.get(key)
        if armed is not None:
            limit_continue._wake(self.state, armed)
        while limit_continue._FIRING:
            await await_until(
                asyncio.gather(*limit_continue._FIRING), what="a continue under way to finish"
            )
        await _TransientSuite._drain_bg(self.state)

    async def next_try(self, clock: ManualClock, key: str = "s1") -> float:
        """Move the clock to the try that is ahead and run it; how long after START it came."""
        due = limit_continue._ARMED[key].resume_at
        clock.advance(due - clock.time())
        await self.wake(key)
        return due - START


def _answers(slot) -> list[str]:
    return [m["content"] for m in slot.messages if m["role"] == "assistant"]


def _cards(slot) -> list[dict]:
    return [m for m in slot.messages if m["role"] == "error" and m["content"].startswith("Error:")]


def _marks(slot) -> list[dict]:
    keys = (busy_retry.TRY_META_KEY, busy_retry.ENDED_META_KEY)
    return [{k: v for k, v in (c.get("meta") or {}).items() if k in keys} for c in _cards(slot)]


@pytest.fixture
def chats(tmp_path, monkeypatch):
    return lambda *script: _Chats(tmp_path, monkeypatch, _Service(*script))


class TestWhatATrySends:
    @pytest.mark.asyncio
    async def test_a_message_that_never_reached_the_harness_goes_out_again(self, chats, clock):
        """No attempt got a session, so the harness never saw the message: it goes out once."""
        chat = chats(ANSWER)
        chat.state.sessions.get_or_create.side_effect = [_error(_THROTTLE)] * 2 + [
            (chat.client, True, False)
        ]
        files = ["/tmp/a b.txt"]
        slot = await chat.say(row_meta={"files": files})
        first = await chat.next_try(clock)  # this try gets no session either
        assert chat.service.prompts == []
        await chat.next_try(clock)

        assert 5 * MINUTE <= first <= 5.7 * MINUTE
        assert len(chat.service.prompts) == 1
        assert "hello" in chat.service.prompts[0]
        assert _RECOVERY not in chat.service.prompts[0]
        assert [m["meta"]["files"] for m in slot.messages if m["role"] == "inject"] == [files] * 2
        assert _answers(slot) == ["all done"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error", [_error(_THROTTLE), _lost_connection()], ids=["throttle", "lost-connection"]
    )
    async def test_a_send_with_an_unknown_outcome_gets_the_recovery_text(self, chats, clock, error):
        """The send began and nothing came back: what ran is unknown, so no message is repeated."""
        chat = chats(("", error), ANSWER)
        await chat.say()
        await chat.next_try(clock)

        assert len(chat.service.prompts) == 2
        assert "hello" in chat.service.prompts[0]
        assert _RECOVERY in chat.service.prompts[1]
        assert _CHECK_FIRST in chat.service.prompts[1]

    @pytest.mark.asyncio
    async def test_an_earlier_quick_attempt_that_was_sent_counts(self, chats, clock, monkeypatch):
        """The last quick attempt got no session, but the first one was sent."""
        monkeypatch.setattr(chat_runner, "TRANSIENT_RETRIES", 1)
        chat = chats(BUSY, ANSWER)
        chat.state.sessions.get_or_create.side_effect = [
            (chat.client, True, False),
            _error(_THROTTLE),
            (chat.client, False, False),
        ]
        await chat.say()
        await chat.next_try(clock)

        assert len(chat.service.prompts) == 2
        assert _RECOVERY in chat.service.prompts[1]

    @pytest.mark.asyncio
    async def test_after_some_output_the_recovery_text_goes_out(self, chats, clock):
        chat = chats(WORDS_THEN_BUSY, BUSY, ANSWER)
        slot = await chat.say()
        await chat.next_try(clock)

        assert _RECOVERY in chat.service.prompts[-1]
        assert sum("hello" in prompt for prompt in chat.service.prompts) == 1
        assert _answers(slot)[-1] == "all done"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("sent", [True, False], ids=["sent", "no-session"])
    async def test_a_try_never_carries_resumes_words(self, chats, clock, sent):
        """A Resume turn that stops: the try does not say that the user asked to carry on."""
        from kiro_crew.dashboard.chat_handlers import continue_slot_turn

        chat = chats(BUSY, BUSY, ANSWER) if sent else chats(BUSY, ANSWER)
        slot = await chat.say()
        if not sent:
            sessions = [_error(_THROTTLE), (chat.client, False, False)]
            chat.state.sessions.get_or_create.side_effect = sessions
        await continue_slot_turn(chat.state, slot, directive_user_origin=True)
        await _TransientSuite._drain_bg(chat.state)
        assert len(chat.service.prompts) == (2 if sent else 1)
        await chat.next_try(clock)
        assert _RECOVERY in chat.service.prompts[-1]


class TestWhenTriesCome:
    @pytest.mark.asyncio
    async def test_three_tries_and_then_none(self, chats, clock):
        chat = chats(BUSY)
        slot = await chat.say()
        times = []
        for _ in range(3):
            assert chat.bells == [], "the bell rang while a try was ahead"
            times.append(await chat.next_try(clock) / MINUTE)

        assert [low <= at <= low * 1.125 for low, at in zip((5, 15, 40), times)] == [True] * 3
        assert "s1" not in limit_continue._ARMED
        assert chat.bells == ["s1"]
        assert _marks(slot) == [
            {},
            {"busy_try": 1},
            {"busy_try": 2},
            {"busy_try": 3, "busy_retry_ended": True},
        ]

    @pytest.mark.asyncio
    async def test_every_passing_fault_counts_and_only_a_throttle_names_a_scope(self, chats):
        chat = chats(("", _error(_SERVER_ERROR)), BUSY)
        for key, named in (("a", False), ("b", True)):
            slot = await chat.say(key=key)
            assert limit_continue._ARMED[key].number == 1
            assert ("scope" in (_cards(slot)[-1].get("meta") or {})) is named

    @pytest.mark.asyncio
    async def test_a_try_that_brings_a_few_words_goes_on_counting(self, chats, clock):
        chat = chats(BUSY, WORDS_THEN_BUSY, BUSY)
        slot = await chat.say()
        await chat.next_try(clock)
        assert limit_continue._ARMED["s1"].number == 2
        assert limit_continue.slot_fields(slot)["busy_retry"]["try"] == 2

    @pytest.mark.asyncio
    async def test_a_try_after_output_has_its_own_quick_continue(self, chats, clock):
        """The one continue after output, spent by the first stop, is there again for a try."""
        chat = chats(WORDS_THEN_BUSY, WORDS_THEN_BUSY, WORDS_THEN_BUSY, ANSWER)
        slot = await chat.say()
        assert len(chat.service.prompts) == 2
        await chat.next_try(clock)
        assert len(chat.service.prompts) == 4
        assert _answers(slot)[-1] == "all done"

    @pytest.mark.asyncio
    async def test_a_long_try_leaves_room_before_the_end(self, chats, clock):
        """A try that worked for 25 minutes: the next is 5 minutes off, not at minute 15."""
        chat = chats(BUSY)
        await chat.say()
        clock.advance(limit_continue._ARMED["s1"].resume_at - clock.time() + 25 * MINUTE)
        now = clock.time()
        await chat.wake()
        assert limit_continue._ARMED["s1"].resume_at >= now + 5 * MINUTE
        assert limit_continue._ARMED["s1"].resume_at <= START + 45 * MINUTE

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("named", "expected"), [(20, 20), (50, None)])
    async def test_a_later_time_the_service_names_counts(self, chats, monkeypatch, named, expected):
        monkeypatch.setattr(
            chat_runner,
            "_shared_dependency_delay",
            lambda _exc, delay, *, slot_key: max(delay, named * MINUTE),
        )
        chat = chats(BUSY)
        slot = await chat.say()
        armed = limit_continue._ARMED.get("s1")
        if expected is None:
            assert armed is None and _marks(slot) == [{}] and chat.bells == ["s1"]
        else:
            assert expected * MINUTE <= armed.resume_at - START <= (expected + 1) * MINUTE

    @pytest.mark.asyncio
    async def test_chats_that_stop_together_do_not_start_together(self, chats):
        chat = chats(BUSY)
        for index in range(20):
            await chat.say(key=f"s{index}")
        planned = [int(armed.resume_at) for armed in limit_continue._ARMED.values()]
        assert len(planned) == 20
        assert len(set(planned)) >= 14, sorted(planned)
        assert max(planned) - min(planned) >= 25

    @pytest.mark.asyncio
    async def test_waiting_sub_agents_are_asked_again_and_cost_no_try(
        self, chats, clock, monkeypatch
    ):
        busy_children = AsyncMock(return_value=SimpleNamespace(status=409))
        monkeypatch.setattr(
            "kiro_crew.dashboard.chat_handlers._subagents_attached_response", busy_children
        )
        chat = chats(BUSY, ANSWER)
        slot = await chat.say()
        first = await chat.next_try(clock)
        for minute in (1, 2):
            fields = limit_continue.slot_fields(slot)["busy_retry"]
            assert (fields["try"], fields["soon"]) == (1, True)
            assert await chat.next_try(clock) == first + minute * MINUTE
        assert len(chat.service.prompts) == 1 and chat.bells == []
        busy_children.return_value = None
        await chat.next_try(clock)
        assert _answers(slot)[-1] == "all done"

    @pytest.mark.asyncio
    async def test_sub_agents_are_not_asked_after_the_45_minutes(self, chats, clock, monkeypatch):
        chat = chats(BUSY)
        await chat.say()
        monkeypatch.setattr(
            "kiro_crew.dashboard.chat_handlers._subagents_attached_response",
            AsyncMock(return_value=SimpleNamespace(status=409)),
        )
        while "s1" in limit_continue._ARMED:
            assert await chat.next_try(clock) <= 45 * MINUTE
        assert len(chat.service.prompts) == 1 and chat.bells == ["s1"]

    @pytest.mark.asyncio
    async def test_a_try_that_ended_late_brings_none_after_the_end(self, chats, clock, monkeypatch):
        chat = chats(BUSY)
        await chat.say()
        monkeypatch.setattr(busy_retry, "_SPREAD_RNG", SimpleNamespace(random=lambda: 1.0))
        clock.advance(40 * MINUTE)
        await chat.wake()
        assert limit_continue._ARMED["s1"].resume_at <= START + 45 * MINUTE

    @pytest.mark.asyncio
    @pytest.mark.parametrize("paused", [False, True])
    async def test_a_computer_that_slept_past_the_end_starts_none(
        self, chats, clock, monkeypatch, paused
    ):
        chat = chats(BUSY, ANSWER)
        await chat.say()
        monkeypatch.setattr(crew_pause, "holds_slot", lambda _slot: paused)
        clock.advance(60 * MINUTE)
        await chat.wake()
        assert len(chat.service.prompts) == 1 and chat.bells == ([] if paused else ["s1"])
        assert "s1" not in limit_continue._ARMED


class TestTheCount:
    @pytest.mark.asyncio
    async def test_another_agents_message_after_the_45_minutes_counts_from_one(self, chats, clock):
        chat = chats(BUSY)
        await chat.say()
        limit_continue.cancel("s1")
        clock.advance(46 * MINUTE)
        await chat.say("next step", _directive_user_origin=False)
        assert limit_continue._ARMED["s1"].number == 1

    @pytest.mark.asyncio
    async def test_a_quick_retry_inside_a_try_is_still_that_try(self, chats, clock, monkeypatch):
        monkeypatch.setattr(chat_runner, "TRANSIENT_RETRIES", 1)
        chat = chats(BUSY)
        slot = await chat.say()
        await chat.next_try(clock)
        assert len(chat.service.prompts) == 4
        assert _marks(slot) == [{}, {"busy_try": 1}]
        assert limit_continue._ARMED["s1"].number == 2

    @pytest.mark.asyncio
    @pytest.mark.parametrize("act", ["answer", "message", "resume"])
    async def test_an_answer_or_a_persons_act_counts_from_one_again(self, chats, clock, act):
        from kiro_crew.dashboard.chat_handlers import continue_slot_turn

        script = [BUSY, BUSY, ANSWER, BUSY] if act == "answer" else [BUSY]
        chat = chats(*script)
        slot = await chat.say()
        await chat.next_try(clock)
        assert limit_continue._ARMED["s1"].number == 2
        if act == "answer":
            await chat.next_try(clock)
            assert "s1" not in limit_continue._ARMED
        if act == "resume":
            await continue_slot_turn(chat.state, slot, directive_user_origin=True)
            await _TransientSuite._drain_bg(chat.state)
        else:  # after an answer another agent's message is enough
            await chat.say("again", _directive_user_origin=act == "message")
        assert limit_continue._ARMED["s1"].number == 1
        assert limit_continue._ARMED["s1"].resume_at >= clock.time() + 5 * MINUTE

    @pytest.mark.asyncio
    async def test_someone_elses_continue_keeps_the_count(self, chats, clock):
        """An agent's or an app's continue is no person's act: the same number comes again."""
        from kiro_crew.dashboard.chat_handlers import continue_slot_turn

        chat = chats(BUSY)
        slot = await chat.say()
        await chat.next_try(clock)
        await continue_slot_turn(chat.state, slot, directive_user_origin=False)
        await _TransientSuite._drain_bg(chat.state)
        assert limit_continue._ARMED["s1"].number == 2


class TestWhatEndsTheWait:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "end",
        ["cancel", "stop", "session-stop", "closed", "switch-row", "message-row", "pause", "off"],
    )
    async def test_nothing_starts_and_no_bell_rings(self, chats, clock, monkeypatch, end):
        from kiro_crew.dashboard import chat_handlers

        chat = chats(BUSY)
        slot = await chat.say()
        armed = limit_continue._ARMED["s1"]
        if end == "cancel":
            assert await _route(chat.state, "DELETE", "s1") == (
                200,
                {"ok": True, "cancelled": True},
            )
        elif end == "stop":  # an agent's: the chat is idle, so a person has no Stop to press
            await chat_handlers.stop_slot_turn(chat.state, slot)
            assert "s1" not in limit_continue._ARMED
        elif end == "session-stop":  # a linked thread's
            monkeypatch.setattr(chat_runner, "_session_stop_generation_for", lambda *_args: 99)
        elif end == "closed":
            del chat.state._slots["s1"]
        elif end == "switch-row":
            await chat_handlers._append_session_switch_notice(slot, "agent", "another-agent")
        elif end == "message-row":
            slot.append("user", "never mind", "msg msg-u")
        elif end == "pause":
            monkeypatch.setattr(crew_pause, "holds_slot", lambda _slot: True)
        else:
            monkeypatch.setattr(busy_retry, "enabled", lambda: False)
        clock.advance(armed.resume_at - clock.time())
        limit_continue._wake(chat.state, armed)
        await chat.wake()
        assert len(chat.service.prompts) == 1
        assert chat.bells == []
        assert "s1" not in limit_continue._ARMED

    @pytest.mark.asyncio
    async def test_a_message_during_the_wait_goes_at_once_and_alone(self, chats, clock):
        chat = chats(BUSY, ANSWER)
        slot = await chat.say()
        await chat.say("something else")
        assert "something else" in chat.service.prompts[1]
        clock.advance(60 * MINUTE)
        await chat.wake()
        assert len(chat.service.prompts) == 2
        assert limit_continue.slot_fields(slot) == {}

    @pytest.mark.asyncio
    async def test_a_cancel_while_the_try_waits_for_the_chat_rings_no_bell(self, chats, clock):
        chat = chats(BUSY, ANSWER)
        slot = await chat.say()
        armed = limit_continue._ARMED["s1"]
        clock.advance(armed.resume_at - clock.time())
        async with slot._lock:
            limit_continue._wake(chat.state, armed)
            await asyncio.sleep(0)
            assert limit_continue.cancel("s1") is True
        await chat.wake()
        assert len(chat.service.prompts) == 1 and chat.bells == []

    @pytest.mark.asyncio
    async def test_a_start_refused_for_good_rings_the_bell_once(self, chats, clock, monkeypatch):
        from kiro_crew.dashboard.chat_handlers import SlotContinueRefusal

        async def _refuse(*_args, **_kwargs):
            raise SlotContinueRefusal("approval pending", "slot_approval_pending")

        chat = chats(BUSY)
        await chat.say()
        monkeypatch.setattr("kiro_crew.dashboard.chat_handlers.continue_slot_turn", _refuse)
        await chat.next_try(clock)
        assert chat.bells == ["s1"]
        assert "s1" not in limit_continue._ARMED

    @pytest.mark.asyncio
    async def test_a_gateway_that_stops_rings_the_bell(self, chats, clock, monkeypatch):
        chat = chats(BUSY)
        await chat.say()
        monkeypatch.setattr("kiro_crew.dashboard.goal_reminder.gateway_stopping", lambda: True)
        await chat.next_try(clock)  # its time comes while the gateway is stopping
        await limit_continue.cancel_all()
        assert len(chat.service.prompts) == 1 and chat.bells == ["s1"]

    @pytest.mark.asyncio
    async def test_an_agents_stop_never_ends_a_limits_wait(self, chats):
        chat = chats(BUSY)
        limit_continue.arm(chat.state, chat.slot(), START + 3600)
        assert busy_retry.cancel(chat.slot()) is False
        assert "s1" in limit_continue._ARMED

    @pytest.mark.asyncio
    async def test_an_app_cannot_cancel_a_try(self, chats):
        chat = chats(BUSY)
        await chat.say()
        status, _body = await _route(chat.state, "DELETE", "s1", headers={"X-Test-App": "some-app"})
        assert status == 403
        assert "s1" in limit_continue._ARMED


class TestWhoGetsNoTry:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "frame",
        [_REFUSED_MODEL, _PLAN_LIMIT, _SIGN_IN, _SPENT_QUOTA, _FINAL_ERROR],
        ids=["model", "plan-limit", "sign-in", "spent-quota", "final-error"],
    )
    async def test_a_card_that_says_what_to_do(self, chats, frame):
        chat = chats(("", _error(frame)))
        slot = await chat.say()
        assert limit_continue.slot_fields(slot) == {}
        assert _marks(slot) == [{}]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("slot_attrs", "turn_args"),
        [
            ({"_app": "notes"}, {}),
            ({"_dashboard_card_exempt": True}, {}),
            ({}, {"_turn_actor": "app"}),
            ({}, {"_directive_channel_origin": True}),
            ({}, {"_directive_self_wake": True, "_directive_loop_id": "loop-1"}),
        ],
        ids=["app-chat", "api-request", "app-turn", "chat-app", "loop"],
    )
    async def test_a_turn_that_is_not_a_persons_own_chat(self, chats, slot_attrs, turn_args):
        chat = chats(BUSY)
        for name, value in slot_attrs.items():
            setattr(chat.slot(), name, value)
        await chat.say(**turn_args)
        assert limit_continue._ARMED == {}

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("name", "value"),
        [
            ("_prompt_depth", 1),
            ("_agent_started", True),
            ("_replay", frozenset({ReplayFamily.MODEL_ACCESS})),
            ("_turn_is_completion", True),
        ],
    )
    async def test_a_turn_that_another_path_brings_back(self, chats, monkeypatch, name, value):
        next_try = busy_retry.next_try

        def _on_such_a_turn(turn, exc):
            setattr(turn, name, value)
            return next_try(turn, exc)

        monkeypatch.setattr(busy_retry, "next_try", _on_such_a_turn)
        await chats(BUSY).say()
        assert limit_continue._ARMED == {}

    @pytest.mark.asyncio
    @pytest.mark.parametrize("act", ["stop", "message"])
    async def test_a_turn_a_person_acted_on_while_it_ran(self, chats, act):
        chat = chats(BUSY, ANSWER)

        def _act():
            if act == "stop":
                chat.slot()._stop_generation += 1
            elif len(chat.service.prompts) == 1:
                chat.slot().queue_append("and this", directive_user_origin=True)

        chat.service.meanwhile = _act
        await chat.say()
        assert limit_continue._ARMED == {}

    def test_the_setting_is_off_at_first_and_read_from_the_file(self, monkeypatch):
        assert _REAL_ENABLED() is False
        turned_on = _load_from_dict({"agent": {"busy_retry_enabled": True}})
        monkeypatch.setattr(busy_retry.KiroCrewConfig, "load", lambda: turned_on)
        assert _REAL_ENABLED() is True

    @pytest.mark.asyncio
    async def test_with_the_setting_off_the_card_and_the_bell_are_as_before(
        self, chats, monkeypatch
    ):
        monkeypatch.setattr(busy_retry, "enabled", lambda: False)
        chat = chats(BUSY)
        slot = await chat.say()
        assert limit_continue._ARMED == {} and slot._busy_tries is None
        assert _marks(slot) == [{}] and chat.bells == ["s1"]
        assert "scope" not in _cards(slot)[-1]["meta"]

    @pytest.mark.asyncio
    async def test_a_plan_limit_on_the_third_try_is_a_limit_stop(self, chats, clock):
        chat = chats(BUSY, BUSY, BUSY, ("", _error(_PLAN_LIMIT)))
        slot = await chat.say()
        for _ in range(3):
            await chat.next_try(clock)
        assert limit_continue.ending_error_row(slot.messages)["meta"]["kind"] == "usage_limit"
        assert "s1" not in limit_continue._ARMED and chat.bells == ["s1"]


class TestATryIsNobodysMessage:
    @pytest.mark.asyncio
    async def test_it_passes_no_gate_that_asks_for_the_persons_own_turn(self, chats, clock):
        chat = chats(BUSY, ANSWER)
        await chat.say(_directive_owner_origin=True)
        entry = limit_continue._ARMED["s1"].entry
        assert not {"_directive_user_origin", "_directive_owner_origin"} & entry.keys()
        await chat.next_try(clock)
        assert chat.service.owners_turn == [True, False]

    @pytest.mark.asyncio
    async def test_it_never_costs_the_chat_its_session(self, chats, clock, monkeypatch):
        """A second failed press asks a test conversation whether this one is broken, and
        may then drop it. A failed try is no press, and the next press still counts."""
        probe = AsyncMock(return_value="ok")
        monkeypatch.setattr(chat_runner, "run_bg_oneliner", probe)
        chat = chats(BUSY)
        await chat.say()
        for _ in range(3):
            await chat.next_try(clock)
        probe.assert_not_awaited()
        chat.state.sessions.discard_conversation.assert_not_awaited()
        await chat.say("again")
        probe.assert_awaited_once()
        await chat.next_try(clock)  # after enough failed presses a try still asks nothing
        probe.assert_awaited_once()

    def test_its_text_is_known_as_the_runners_own(self):
        """So it renews none of the one-time replays that a person's message does."""
        assert _BUSY_SERVICE_RECOVER_MSG in _SYNTHETIC_RECOVERY_MSGS

    def test_a_restored_row_cannot_claim_to_be_a_try(self):
        from kiro_crew.dashboard.chat_handlers import RESERVED_ROW_META_KEYS

        assert busy_retry.TRY_META_KEY in RESERVED_ROW_META_KEYS


class TestOneChatFirst:
    async def _two(self, chats, clock, *script):
        chat = chats(BUSY, BUSY, *script)
        await chat.say(key="a")
        await chat.say(key="b")
        first, other = sorted(limit_continue._ARMED.values(), key=lambda armed: armed.resume_at)
        clock.advance(other.resume_at - clock.time())
        return chat, first, other

    @pytest.mark.asyncio
    async def test_the_others_wait_for_the_first_output(self, chats, clock):
        chat, first, other = await self._two(chats, clock, ANSWER)
        assert first.due() is True
        assert other.due() is False
        assert limit_continue.slot_fields(chat.slot(other.key))["busy_retry"]["soon"] is True
        await chat.wake(first.key)
        clock.advance(busy_retry.LOOK_AGAIN_SECS)
        assert other.due() is True

    def test_an_approval_is_an_output_too(self):
        """The place is freed at the events the runner takes for the start of an answer."""
        kinds = {EVENT_TEXT_CHUNK, EVENT_THINKING_CHUNK, EVENT_TOOL_CALL, EVENT_PERMISSION_REQUEST}
        assert kinds <= chat_runner._TODO_BLOCK_READ_EVENT_KINDS

    @pytest.mark.asyncio
    async def test_the_others_wait_with_a_refused_first_chat(self, chats, clock):
        chat, first, other = await self._two(chats, clock, BUSY)
        await chat.wake(first.key)
        again = limit_continue._ARMED[first.key]
        assert (again.number, other.number) == (2, 1)
        assert again.resume_at <= other.resume_at <= other.end

    @pytest.mark.asyncio
    async def test_two_minutes_are_the_longest_wait(self, chats, clock):
        _chat, first, other = await self._two(chats, clock, ANSWER)
        assert first.due() is True
        assert other.due() is False
        clock.advance(busy_retry.FIRST_CHAT_SECS)
        assert other.due() is True

    @pytest.mark.asyncio
    async def test_a_chat_at_its_own_end_gives_up_while_another_tries(self, chats, clock):
        chat, first, other = await self._two(chats, clock, ANSWER)
        assert first.due() is True
        other.end = clock.time()
        assert other.due() is False
        assert other.key not in limit_continue._ARMED and chat.bells == [other.key]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("why", ["moved-on", "refused"])
    async def test_none_waits_for_a_chat_that_does_not_start(self, chats, clock, monkeypatch, why):
        chat, first, other = await self._two(chats, clock, ANSWER)
        if why == "moved-on":
            chat.slot(first.key).append("user", "never mind", "msg msg-u")
        else:
            monkeypatch.setattr(
                "kiro_crew.dashboard.chat_handlers._subagents_attached_response",
                AsyncMock(return_value=SimpleNamespace(status=409)),
            )
        await chat.wake(first.key)
        assert len(chat.service.prompts) == 2
        assert other.due() is True

    @pytest.mark.asyncio
    async def test_only_the_chats_that_would_go_sooner_are_held_back(self, chats, clock):
        """Not by a first stop, not in another scope, and never moved to an earlier time."""
        chat = chats(BUSY)
        await chat.say(key="later")
        await chat.next_try(clock, "later")
        await chat.next_try(clock, "later")
        later = limit_continue._ARMED["later"].resume_at
        await chat.say(key="first")
        await chat.say(key="sooner")
        chat.state.sessions.allocation_requested_model.return_value = "model-b"
        await chat.say(key="other-limit")
        armed = limit_continue._ARMED
        planned = {key: armed[key].resume_at for key in armed}
        chat.state.sessions.allocation_requested_model.return_value = "model-a"
        await chat.say(key="another-first-stop")
        assert all(armed[key].resume_at == at for key, at in planned.items())
        clock.advance(planned["first"] - clock.time())
        await chat.wake("first")
        assert armed["sooner"].resume_at >= armed["first"].resume_at
        assert armed["other-limit"].resume_at == planned["other-limit"]
        assert armed["later"].resume_at == later

    @pytest.mark.asyncio
    async def test_a_limit_per_user_counts_every_model(self, chats):
        chat = chats(("", _error(_PER_USER)), ("", _error(_PER_USER)), BUSY)
        for key, model in (("a", "model-a"), ("b", "model-b"), ("c", "model-b")):
            chat.state.sessions.allocation_requested_model.return_value = model
            slot = await chat.say(key=key)
            assert _cards(slot)[-1]["meta"]["model"] == model
        scopes = {key: armed.scope for key, armed in limit_continue._ARMED.items()}
        assert scopes["a"] == scopes["b"] == "provider:kiro-user"
        assert scopes["c"].startswith("provider:") and scopes["c"].endswith(":model-b")
