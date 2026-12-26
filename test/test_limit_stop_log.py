"""The counter of real stops at a plan limit or a busy service (``limit_stop_log``).

Each kind of stop writes one line, and one more when it is over: driven through real chat
turns off the real queue, the real sub-agent run loop and the real job service, with only
the provider's stream faked. The file names nobody and nothing, and a disk that fails or
hangs never reaches a turn.
"""

from __future__ import annotations

import json
import queue
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from test_dashboard_chat import TestRunChatModelFallback as _ChatSuite
from test_model_unavailable_settles_turn import _FIVE_XX_FRAME, _NAMED_FRAME, _THROTTLE_FRAME
from test_runloop_integration import (
    _complete,
    _drain_posted,
    _fast_coordinator,
    _mock_sessions,
    _ready_manager,
    _text,
)
from usage_limit_fakes import kas_402_error

from kiro_crew import limit_stop_log, quiescence, usage_limit_pause
from kiro_crew.acp.client import AcpError, _raise_acp_error
from kiro_crew.acp.types import STOP_REASON_END_TURN
from kiro_crew.agent_sdk.backends import ACP_BACKEND_CLAUDE, ACP_BACKEND_KIRO
from kiro_crew.agent_sdk.drivers.acp_vocab import AcpRequestTimeout
from kiro_crew.config import config_dir
from kiro_crew.cron import CronService
from kiro_crew.dashboard import chat_handlers, chat_runner
from kiro_crew.dashboard import chat_utils_injected_rows as rows
from kiro_crew.dashboard.chat_runner import _start_next_queued_turn
from kiro_crew.dashboard.chat_utils import MODEL_UNAVAILABLE_KIND
from kiro_crew.dashboard.session_control import containment_meta
from kiro_crew.llm_helpers import TRANSIENT_RETRIES
from kiro_crew.messaging.commands import spawn_task_reply
from kiro_crew.testing.wait import async_wait_until, await_until

SECRET = "the secret plan for Zanzibar"
IN_TWO_HOURS = "Your 5-hour limit is reached. It resets in 2 hours."
NO_RESET = "The monthly usage limit has been reached"
#: Claude Code sends its refusal as one piece of reply text just before the error.
REFUSAL = "You've hit your 5-hour limit"
FIRST_LINE = [
    "id",
    "stopped_at",
    "harness",
    "cause",
    "resets_in_min",
    "what",
    "sent_by",
    "you_wrote_min_ago",
    "waiting",
]
SECOND_LINE = ["id", "over_at", "how", "try", "you_wrote_min_ago_then"]


def _raised(frame: dict[str, Any], backend: str = "kas") -> AcpError:
    with pytest.raises(AcpError) as excinfo:
        _raise_acp_error(frame, ["claude-test-model"], backend=backend)
    return excinfo.value


def _limit(message: str = IN_TWO_HOURS) -> AcpError:
    return _raised(kas_402_error(message))


def _busy() -> AcpError:
    return _raised(_THROTTLE_FRAME)


def _refused_model() -> AcpError:
    return _raised({**_NAMED_FRAME, "data": "The model 'claude-test-model' is not available."})


def _slow_start() -> AcpRequestTimeout:
    """A harness that did not start in time; its text quotes a tool server of this computer."""
    exc = AcpRequestTimeout("Request session/new timed out after 90s (failed: x (ECONNREFUSED))")
    exc.session_start_failed = True
    return exc


def _sent(outcome: Any) -> tuple[list[str], Exception | None]:
    """What the provider does in one turn: pieces of text, then an error or a proper end."""
    if isinstance(outcome, tuple):
        return list(outcome[:-1]), outcome[-1]
    return ([], outcome) if isinstance(outcome, Exception) else ([outcome], None)


def _settle() -> None:
    """Wait until the writer thread has done every step posted so far."""
    done = threading.Event()
    limit_stop_log._post(lambda book: done.set())
    assert done.wait(20), "the counter's writer did not get to the end of its queue"


def _file() -> Path:
    return config_dir() / "logs" / limit_stop_log.STOPS_FILE


def _lines() -> list[dict[str, Any]]:
    _settle()
    if not _file().exists():
        return []
    return [json.loads(line) for line in _file().read_text(encoding="utf-8").splitlines()]


def _stops() -> list[tuple[Any, ...]]:
    """Each stop in order: cause, sender, how it ended and by which try (None: still open)."""
    lines = _lines()
    ends = {line["id"]: line for line in lines if "over_at" in line}
    starts = [line for line in lines if "stopped_at" in line]
    assert len(starts) + len(ends) == len(lines), "a stop is over once"
    assert len({line["id"] for line in starts}) == len(starts), "a stop starts once"
    return [
        (
            line["cause"],
            line["sent_by"],
            *((end["how"], end["try"]) if (end := ends.get(line["id"])) else (None, None)),
        )
        for line in starts
    ]


def _restart(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Drop what the writer holds in memory: it reads the files again, as after a restart."""
    home = config_dir()
    _settle()
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "another-home"))
    _settle()
    monkeypatch.setenv("KIROCREW_HOME", str(home))


@pytest.fixture(autouse=True)
def _fresh(_floor_monkeypatch: pytest.MonkeyPatch):
    # A mock carries no backend; each client below names its harness itself.
    _floor_monkeypatch.setattr(
        "kiro_crew.metrics.harness.harness_of",
        lambda client: vars(client).get("harness_name", "unknown") if client else "unknown",
    )
    usage_limit_pause.reset_state()
    yield
    usage_limit_pause.reset_state()
    _settle()


class _Chat:
    """One chat on real turns. ``outcomes`` is what the provider does, turn by turn: the
    text it answers with, an error, or pieces of text and then an error."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **made: Any) -> None:
        monkeypatch.setattr("kiro_crew.dashboard.chat_runner._agent_fallback_chain", lambda: ())
        self.outcomes: list[Any] = []
        self.state = _ChatSuite._make_state(tmp_path, monkeypatch)
        self.client = _ChatSuite._client(self._stream)
        self.client.harness_name = "claude"
        _ChatSuite._wire_sessions(self.state, self.client)
        self.slot = self.state.get_or_create_slot("the-chat-name", **made)
        self.slot._titled = True
        #: Runs inside the provider's stream, before the outcome.
        self.meanwhile: Callable[[], None] = lambda: None

    async def _stream(self, _msg: str):
        from kiro_crew.providers.base import EVENT_COMPLETE, EVENT_TEXT_CHUNK, LLMEvent

        self.meanwhile()
        texts, exc = _sent(self.outcomes.pop(0))
        for text in texts:
            yield LLMEvent(kind=EVENT_TEXT_CHUNK, text=text)
        if exc is not None:
            raise exc
        yield LLMEvent(kind=EVENT_COMPLETE)

    async def _run(self, start: Any, outcomes: tuple[Any, ...]) -> None:
        self.outcomes[:] = outcomes
        with patch("asyncio.sleep", new_callable=AsyncMock):  # flake-ok: no time assertion
            await start
            await _ChatSuite._drain_bg(self.state)
        assert self.outcomes == [], f"the turns met every outcome: {self.slot.messages}"

    async def send(
        self, *outcomes: Any, person: bool = True, text: str = SECRET, **entry: Any
    ) -> None:
        """Queue one message and run it: a person's, or with *entry* anyone else's."""
        if person:
            quiescence.note_user_input(self.state.sessions)
        entry["meta"] = {**containment_meta(self.state, self.slot), **entry.get("meta", {})}
        self.slot.queue_append(text, directive_user_origin=person, **entry)
        await self._run(_start_next_queued_turn(self.state, self.slot), outcomes)

    async def go_on(
        self, *outcomes: Any, via: str = "", person: bool = True, linked: bool = False
    ) -> None:
        """Press Resume, in a *linked* chat app too, or let something else do it (*via*)."""
        await self._run(
            chat_handlers.continue_slot_turn(
                self.state,
                self.slot,
                directive_user_origin=person,
                directive_channel_origin=linked,
                via=via,
            ),
            outcomes,
        )


def _tries(exc: Callable[[], AcpError] = _busy) -> list[AcpError]:
    """A turn a busy service ends: its quick tries fail too."""
    return [exc() for _ in range(TRANSIENT_RETRIES + 1)]


# ---- chats --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_limit_writes_one_line_and_one_more_when_you_write(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    (first,) = _lines()
    assert list(first) == FIRST_LINE
    assert first["harness"] == "claude" and first["cause"] == "limit"
    assert first["resets_in_min"] == 120
    assert first["what"] == "chat" and first["sent_by"] == "you"
    assert first["you_wrote_min_ago"] == 0
    assert first["waiting"]["messages"] == 0 and first["waiting"]["commands"] == 0

    await chat.send("answered")
    assert _stops() == [("limit", "you", "you_wrote", "none")]
    second = _lines()[1]
    assert list(second) == SECOND_LINE
    assert second["id"] == first["id"] and second["you_wrote_min_ago_then"] == 0
    # The chat went on: later turns are nobody's stop.
    await chat.send("answered again")
    assert len(_lines()) == 2


@pytest.mark.asyncio
async def test_a_busy_service_counts_once_after_the_quick_tries(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(*_tries())
    assert _stops() == [("busy", "you", None, None)]
    assert _lines()[0]["resets_in_min"] == "unknown"


@pytest.mark.asyncio
async def test_what_a_quick_try_gets_through_is_no_stop(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_busy(), _busy(), "answered")
    assert _lines() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcomes",
    [
        [_refused_model() for _ in range(TRANSIENT_RETRIES + 1)],
        [_slow_start()],
        [AcpError("its folder was refused", transient=True) for _ in range(TRANSIENT_RETRIES + 1)],
        [AcpError("invalid request", transient=False)],
    ],
    ids=["refused model", "slow start", "fault of this computer", "another error"],
)
async def test_what_is_no_limit_and_no_busy_service_is_no_stop(tmp_path, monkeypatch, outcomes):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(*outcomes)
    assert _ChatSuite()._err_texts(chat.slot), "premise: the turn ended on an error card"
    assert _lines() == []


@pytest.mark.parametrize(
    ("last", "kind", "counts"),
    [(_busy, MODEL_UNAVAILABLE_KIND, False), (_refused_model, None, True)],
    ids=["chosen model refused, its fallback busy", "chosen model busy, its fallback refused"],
)
def test_after_a_fallback_the_chosen_model_decides(last, kind, counts):
    # The error card is judged by the chosen model too: *kind* is the card's.
    turn = SimpleNamespace(sessions=None, limit_stop={})
    limit_stop_log.turn_refused(turn, last(), kind)
    assert (turn.limit_stop["line"] is not None) is counts


@pytest.mark.asyncio
async def test_an_error_after_some_output_is_a_stop_too(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(("half an answer", _limit()))
    assert _stops() == [("limit", "you", None, None)]


@pytest.mark.asyncio
async def test_a_refusal_sent_as_text_is_no_answer(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send((REFUSAL, _limit()))
    await chat.go_on((REFUSAL, _limit()))
    # An error that is no stop of its own leaves the chat as stopped as it was.
    await chat.go_on((REFUSAL, AcpError("invalid request", transient=False)))
    assert _stops() == [
        ("limit", "you", "stopped_again", "resume"),
        ("limit", "you", None, None),
    ]
    await chat.go_on((REFUSAL, _busy()), (REFUSAL, _busy()))
    await chat.go_on("answered")
    assert _stops()[1:] == [
        ("limit", "you", "stopped_again", "resume"),
        ("busy", "you", "you_resumed", "resume"),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("harness", "answers"),
    [(ACP_BACKEND_CLAUDE, ["limit: 100% used"]), (ACP_BACKEND_KIRO, ["100% used"]), ("kas", [])],
    ids=["claude code", "kiro cli", "kiro agent, where Kiro Crew answers"],
)
async def test_usage_typed_in_a_stopped_chat_ends_no_stop(tmp_path, monkeypatch, harness, answers):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    monkeypatch.setattr(chat_runner, "_slash_command_backend", AsyncMock(return_value=harness))
    chat.client.stream_command = MagicMock(side_effect=chat._stream)
    await chat.send(*answers, text="/usage")
    assert chat.client.stream_command.call_count == len(answers), "premise: who answers"
    assert _ChatSuite()._assistant_texts(chat.slot), "premise: it was answered"
    assert _stops() == [("limit", "you", None, None)]
    await chat.send("answered")
    assert _stops() == [("limit", "you", "you_wrote", "none")]


@pytest.mark.parametrize("worked", [{"_turn_thought": "hm"}, {"_turn_tool_calls": ["read"]}])
def test_a_command_the_model_worked_on_is_an_answer(worked):
    turn = SimpleNamespace(**{"is_slash": True, "_turn_thought": "", **worked})
    assert limit_stop_log._answered(turn)


@pytest.mark.asyncio
async def test_an_answer_cut_short_went_on_before_it_stopped_again(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    await chat.go_on(("half an ", "answer", REFUSAL, _limit()))
    assert _stops() == [
        ("limit", "you", "you_resumed", "resume"),
        ("limit", "you", None, None),
    ]


@pytest.mark.asyncio
async def test_a_second_stop_ends_the_first_and_opens_its_own(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    await chat.send(*_tries(lambda: _raised(_FIVE_XX_FRAME)))
    await chat.go_on(_limit())
    assert _stops() == [
        ("limit", "you", "stopped_again", "none"),
        ("busy", "you", "stopped_again", "resume"),
        ("limit", "you", None, None),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("via", "person", "ended"),
    [
        ("", True, ("you_resumed", "resume")),
        ("", False, ("by_itself", "resume")),
        ("resume_all", True, ("you_resumed", "resume_all")),
        # What the card's "Continue automatically" passes at the reset.
        ("usage_limit_reset", True, ("by_itself", "usage_limit_reset")),
        ("session_control", False, ("by_itself", "session_control")),
        # A try somebody adds later is named by the ``via`` it passes.
        ("busy_5_min", False, ("by_itself", "busy_5_min")),
    ],
)
async def test_the_try_that_got_through_is_named(tmp_path, monkeypatch, via, person, ended):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    # Its own quick tries keep the name.
    await chat.go_on(_busy(), _busy(), "answered", via=via, person=person)
    assert _stops() == [("limit", "you", *ended)]
    assert not any(
        limit_stop_log.VIA_META_KEY in (row.get("meta") or {}) for row in chat.slot.messages
    )


@pytest.mark.asyncio
async def test_a_resume_from_a_linked_chat_app_is_yours(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    await chat.go_on("answered", via="code_channel_resume", person=False, linked=True)
    assert _stops() == [("limit", "you", "you_resumed", "code_channel_resume")]


@pytest.mark.asyncio
async def test_going_on_with_another_harness_is_a_move(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    chat.client.harness_name = "codex"
    await chat.send("answered")
    assert _stops() == [("limit", "you", "moved", "none")]


@pytest.mark.asyncio
async def test_a_stop_pressed_on_the_next_attempt_ends_it(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())

    def press_stop() -> None:
        chat.slot._stop_generation += 1

    chat.meanwhile = press_stop
    # The attempt meets the limit again, but the person had stopped it: no second stop.
    await chat.send(_limit())
    assert _stops() == [("limit", "you", "cancelled", "none")]


@pytest.mark.asyncio
async def test_closing_the_chat_ends_it(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    await chat_handlers._close_slot(chat.state, chat.slot, chat.slot.key)
    assert _stops() == [("limit", "you", "cancelled", "none")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("entry", "sent_by"),
    [
        ({"meta": {"turnActor": "crew", "relay": {"from": "x"}}}, "agent"),
        ({"meta": {"turnActor": "app"}}, "program"),
        ({"meta": {}}, "unknown"),
    ],
    ids=["another chat", "a program", "nobody said"],
)
async def test_the_sender_is_named_and_kept_behind_a_resume(tmp_path, monkeypatch, entry, sent_by):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit(), person=False, **entry)
    # The Resume's own row opens the next turn; its work is still the sender's.
    await chat.go_on(_limit())
    assert [stop[1] for stop in _stops()] == [sent_by, sent_by]


@pytest.mark.asyncio
async def test_a_note_is_not_taken_for_a_loop(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit(), person=False, kind=rows.AUTOMATION_NOTICE_KIND)
    assert _stops() == [("limit", "note", None, None)]
    turn = MagicMock(_queued_entries=({"kind": rows.SUBAGENT_HEALTH_PROMPT_KIND},))
    assert limit_stop_log._sent_by(turn) == "note"


@pytest.mark.parametrize(
    ("row", "sent_by"),
    [
        ({"role": "user", "meta": {"human": True}}, "you"),
        ({"role": "user", "meta": {"relay": {"from": "x"}}}, "agent"),
        ({"role": "user", "meta": {"turnActor": "app"}}, "program"),
        ({"role": "user", "meta": {"turnActor": "cron"}}, "job"),
        ({"role": "user", "meta": {}}, "unknown"),
        ({"role": "nudge"}, "loop"),
        ({"role": "subagent"}, "subagent_result"),
        ({"role": "inject", "meta": {"injectKind": "synthesis"}}, "subagent_result"),
        ({"role": "inject", "meta": {"injectKind": "cron"}}, "job"),
        ({"role": "inject", "meta": {"injectKind": "webhook"}}, "program"),
        ({"role": "inject", "meta": {"injectKind": "automation"}}, "note"),
    ],
)
def test_a_recovery_row_is_looked_past_to_the_real_sender(row, sent_by):
    turn = MagicMock()
    turn._queued_entries = ({"kind": rows.SYNTHETIC_RECOVERY_KIND},)
    turn.slot.messages = [
        {"role": "user", "meta": {"human": True}},
        row,
        {"role": "error", "content": "limit"},
        {"role": "user", "meta": {"human": True, "steer": True}},
        {"role": "inject", "meta": {"injectKind": "recovery"}},
        {"role": "assistant", "content": "partial"},
    ]
    assert limit_stop_log._sent_by(turn) == sent_by
    turn.slot.messages = [{"role": "inject", "meta": {"injectKind": "recovery"}}]
    assert limit_stop_log._sent_by(turn) == "unknown"


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["another chat", "a program"])
async def test_a_chat_no_person_opened_is_named_as_that(tmp_path, monkeypatch, by):
    chat = _Chat(tmp_path, monkeypatch, app="an-app" if by == "a program" else "")
    chat.slot._created_by = "another-chat" if by == "another chat" else ""
    await chat.send(_limit(), person=False, meta={"turnActor": "crew"})
    assert _lines()[0]["what"] == "agent_chat"


@pytest.mark.asyncio
async def test_what_waits_is_counted_or_unknown(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    chat.state.subagents = MagicMock()
    chat.state.subagents.running_agents_for.return_value = [1, 2]
    monkeypatch.setattr("kiro_crew.autonudge.get_instance", MagicMock(side_effect=RuntimeError))
    turn = MagicMock(state=chat.state, slot=chat.slot, client=None)
    chat.slot.queue_append("one")
    waiting = limit_stop_log._waiting(turn)
    assert waiting["messages"] == 1 and waiting["subagents"] == 2
    assert waiting["loops"] == "unknown"


@pytest.mark.asyncio
async def test_minutes_since_you_wrote_are_unknown_until_you_write(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit(), person=False, meta={"turnActor": "crew"})
    assert _lines()[0]["you_wrote_min_ago"] == "unknown"


# ---- the file -----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_files_name_nobody_and_nothing(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    chat.slot._created_by = "another-chat-key"
    await chat.send(_limit())
    await chat.go_on(_limit())
    _settle()
    ties = _file().with_name(limit_stop_log.OPEN_FILE).read_text(encoding="utf-8")
    text = _file().read_text(encoding="utf-8") + ties
    for private in (SECRET, "Zanzibar", chat.slot.key, "dashboard:", "another-chat", IN_TWO_HOURS):
        assert private not in text
    assert str(tmp_path) not in text and "/" not in text
    # One open stop, tied by two random-looking numbers.
    ((stop_id, digest),) = json.loads(ties).items()
    assert len(stop_id) == len(digest) == 16
    allowed = {*FIRST_LINE, *SECOND_LINE}
    assert all(set(line) <= allowed for line in _lines())


@pytest.mark.asyncio
async def test_a_temporary_chat_leaves_no_tie(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch, memory_mode="temporary")
    await chat.send(_limit())
    assert len(_lines()) == 1
    ties = _file().with_name(limit_stop_log.OPEN_FILE)
    assert json.loads(ties.read_text(encoding="utf-8")) == {}
    # In the same process its stop still finds its end.
    await chat.send("answered")
    assert _stops() == [("limit", "you", "you_wrote", "none")]


@pytest.mark.asyncio
async def test_a_stop_open_at_a_restart_still_gets_its_second_line(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    _restart(monkeypatch, tmp_path)
    await chat.go_on("answered")
    assert _stops() == [("limit", "you", "you_resumed", "resume")]


@pytest.mark.asyncio
async def test_a_stop_in_the_older_file_still_finds_its_end(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    (first,) = _lines()
    _file().rename(_file().with_name(_file().name + ".1"))
    _restart(monkeypatch, tmp_path)
    await chat.send("answered")
    (second,) = _lines()
    assert (second["id"], second["how"]) == (first["id"], "you_wrote")


@pytest.mark.asyncio
async def test_a_stop_nothing_followed_ends_after_seven_days(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    await chat.send(_limit())
    (line,) = _lines()
    stopped = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=8)
    line["stopped_at"] = stopped.strftime("%Y-%m-%dT%H:%M:%SZ")
    orphan = {**line, "id": "f" * 16}
    _file().write_text(json.dumps(line) + "\nnot json\n" + json.dumps(orphan) + "\n")
    _restart(monkeypatch, tmp_path)
    over = [entry for entry in _read_after_step() if "over_at" in entry]
    assert {entry["id"] for entry in over} == {line["id"], orphan["id"]}
    for entry in over:
        assert (entry["how"], entry["try"]) == ("nothing_7_days", "none")
        assert entry["you_wrote_min_ago_then"] == "unknown"
        assert datetime.fromisoformat(entry["over_at"]) == stopped + timedelta(days=7)
    # What comes later is a new story.
    await chat.send("answered")
    assert len(_read_after_step()) == 4


def _read_after_step() -> list[dict[str, Any]]:
    """The readable lines, after one step of the writer."""
    _settle()
    found = []
    for line in _file().read_text(encoding="utf-8").splitlines():
        if line.startswith("{"):
            found.append(json.loads(line))
    return found


@pytest.mark.asyncio
async def test_a_failed_write_keeps_the_turn_and_goes_out_later(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    real, broken = limit_stop_log.append_record, MagicMock(return_value=False)
    monkeypatch.setattr(limit_stop_log, "append_record", broken)
    monkeypatch.setattr(limit_stop_log, "atomic_write", MagicMock(side_effect=OSError("full")))
    await chat.send(_limit())
    assert _lines() == [] and broken.called
    assert _ChatSuite()._err_texts(chat.slot), "the turn ended on its card as ever"
    monkeypatch.setattr(limit_stop_log, "append_record", real)
    await chat.send("answered")
    assert _stops() == [("limit", "you", "you_wrote", "none")]


@pytest.mark.asyncio
async def test_a_hanging_disk_delays_no_turn(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    real, free = limit_stop_log.append_record, threading.Event()

    def hangs(*args: Any) -> bool:
        assert free.wait(20)
        return real(*args)

    monkeypatch.setattr(limit_stop_log, "append_record", hangs)
    try:
        await chat.send(_limit())
        await chat.send("answered")
        assert _ChatSuite()._assistant_texts(chat.slot)[-1] == "answered"
        assert not _file().exists()
    finally:
        free.set()
    assert _stops() == [("limit", "you", "you_wrote", "none")]


@pytest.mark.asyncio
async def test_a_writer_that_could_not_start_is_tried_again(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    no_thread_left = MagicMock()
    no_thread_left.Thread.return_value.start.side_effect = RuntimeError("can't start new thread")
    with patch.multiple(limit_stop_log, _steps=queue.SimpleQueue(), _writer=None):
        with patch.object(limit_stop_log, "threading", no_thread_left):
            await chat.send(_limit())
        assert _ChatSuite()._err_texts(chat.slot), "the turn ended on its card as ever"
        assert no_thread_left.Thread.called and not _file().exists()
        await chat.send("answered")
        assert _stops() == [("limit", "you", "you_wrote", "none")]
        limit_stop_log._post(lambda book: sys.exit())  # ends the writer of this test's own queue


@pytest.mark.asyncio
async def test_a_fault_in_the_counter_never_reaches_a_turn(tmp_path, monkeypatch):
    chat = _Chat(tmp_path, monkeypatch)
    monkeypatch.setattr(limit_stop_log, "_now", MagicMock(side_effect=RuntimeError("boom")))
    await chat.send(_limit())
    await chat.send("answered")
    assert _ChatSuite()._assistant_texts(chat.slot)[-1] == "answered"
    assert _lines() == []


# ---- sub-agents ---------------------------------------------------------------------


def _provider(*outcomes: Any) -> Any:
    """A sub-agent's stream factory; *outcomes* as in :class:`_Chat`, one per call."""
    left = list(outcomes)

    def factory(_msg: str, *_a: Any, **_kw: Any) -> Any:
        async def _gen():
            texts, exc = _sent(left.pop(0))
            for text in texts:
                yield _text(text)
            if exc is not None:
                raise exc
            yield _complete(STOP_REASON_END_TURN)

        return _gen()

    return factory


async def _manager_with(*outcomes: Any) -> Any:
    sessions = _mock_sessions(_provider(*outcomes))
    sessions._provider.harness_name = "claude"
    sessions.get_provider = MagicMock(return_value=sessions._provider)
    sessions.final_drain_started = False
    return await _ready_manager(sessions)


def _started(mgr: Any, **kwargs: Any) -> Any:
    """A sub-agent as an agent's own tool starts it, with the mark ``POST /api/spawn`` leaves."""
    info = mgr.spawn(SECRET, **kwargs)
    info._spawned_under = ("the-chat-name", None, 1)
    return info


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_waits_for_the_reset_and_goes_on_by_itself():
    mgr = await _manager_with(_limit(), "done", _limit(), "done")
    clock = [time.time()]
    coordinator = _fast_coordinator(mgr, clock=lambda: clock[0])
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        await async_wait_until(lambda: bool(coordinator.scopes()) and mgr._running_count == 0)
        assert _stops() == [("limit", "agent", None, None)]
        (line,) = _lines()
        assert (line["what"], line["harness"], line["resets_in_min"]) == ("subagent", "claude", 120)
        assert line["waiting"] == "unknown"
        clock[0] += 2 * 3600 + 60
        mgr._taskq_pump()
        await await_until(mgr._tasks[info.id], what="the run finishes after the reset")
    assert info.outcome == "completed"
    assert _stops() == [("limit", "agent", "by_itself", "usage_limit_reset")]
    assert info.id not in _file().read_text(encoding="utf-8")


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
@pytest.mark.parametrize(
    ("second", "first_ends"),
    [((REFUSAL,), "stopped_again"), (("half an ", "answer", REFUSAL), "by_itself")],
    ids=["refused at once", "after some output"],
)
async def test_a_sub_agent_meets_its_limit_twice(second, first_ends):
    mgr = await _manager_with((REFUSAL, _limit()), (*second, _limit()), "done")
    clock = [time.time()]
    _fast_coordinator(mgr, clock=lambda: clock[0])
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        run = mgr._tasks[info.id]
        for stops in (1, 2):
            await async_wait_until(lambda: len(_stops()) == stops and mgr._running_count == 0)
            clock[0] += 2 * 3600 + 60
            mgr._taskq_pump()
        await await_until(run, what="the run finishes after the second reset")
    assert info.outcome == "completed"
    assert _stops() == [
        ("limit", "agent", first_ends, "usage_limit_reset"),
        ("limit", "agent", "by_itself", "usage_limit_reset"),
    ]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_that_ends_at_a_limit_gave_up():
    mgr = await _manager_with(_limit(NO_RESET))
    _fast_coordinator(mgr)
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        await await_until(mgr._tasks[info.id], what="the run ends")
    assert info.outcome == "failed"
    assert _stops() == [("limit", "agent", "gave_up", "none")]
    assert _lines()[0]["resets_in_min"] == "unknown"


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
@pytest.mark.parametrize(
    ("waits", "stops"),
    [
        (TRANSIENT_RETRIES, []),
        (TRANSIENT_RETRIES + 3, [("busy", "agent", "by_itself", "busy_wait")]),
    ],
    ids=["as short as a chat's quick tries", "longer: one stop, however often it waits"],
)
async def test_a_sub_agent_at_a_busy_service(waits, stops):
    mgr = await _manager_with(*(_busy() for _ in range(waits)), "done")
    coordinator = _fast_coordinator(mgr)
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        run = mgr._tasks[info.id]
        while not run.done():
            for scope in coordinator.scopes():
                coordinator.recovered(scope)
            mgr._taskq_pump()
            await _drain_posted(mgr)
    assert info.outcome == "completed", info.error
    assert _stops() == stops


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_whose_harness_starts_too_slowly_is_no_stop():
    mgr = await _manager_with()
    mgr._sessions.get_or_create = AsyncMock(side_effect=_slow_start())
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        await await_until(mgr._tasks[info.id], what="the run ends")
    assert info.outcome == "failed"
    assert _lines() == []


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_stopping_a_waiting_sub_agent_ends_its_stop():
    mgr = await _manager_with(_limit(), "never")
    coordinator = _fast_coordinator(mgr)
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        await async_wait_until(lambda: bool(coordinator.scopes()) and mgr._running_count == 0)
        assert await mgr.cancel(info.id)
    assert _stops() == [("limit", "agent", "cancelled", "none")]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_shutdown_leaves_a_waiting_sub_agents_stop_open():
    mgr = await _manager_with(_limit(), "never")
    coordinator = _fast_coordinator(mgr)
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        run = mgr._tasks[info.id]
        await async_wait_until(lambda: bool(coordinator.scopes()) and mgr._running_count == 0)
        await mgr.cancel_all()
    assert run.done()
    assert _stops() == [("limit", "agent", None, None)]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_that_goes_on_with_the_next_harness_moved(monkeypatch):
    from kiro_crew import acp_failover_chain

    chain = {"enabled": True, "chain": ["codex", "claude"]}
    monkeypatch.setattr(acp_failover_chain, "_failover_block", lambda: chain)
    monkeypatch.setattr(acp_failover_chain, "_available_backends", lambda: chain["chain"])
    mgr = await _manager_with(_limit(), "done")
    mgr._sessions.forget_conversation_if_sid = MagicMock(return_value=(True, "sid"))
    mgr._sessions.aflush = AsyncMock()
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr, backend="codex")
        await async_wait_until(lambda: info.done)
    assert (info.failover_from, info.outcome) == ("codex", "completed")
    assert _stops() == [("limit", "agent", "moved", "failover")]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_that_keeps_what_it_had_gave_up():
    failed = {**_THROTTLE_FRAME, "data": "Kiro failed to generate a response"}
    mgr = await _manager_with(*[("half an ", "answer", _raised(failed)) for _ in range(2)])
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = _started(mgr)
        await await_until(mgr._tasks[info.id], what="the run ends")
    assert info.outcome == "completed", info.error
    assert _stops() == [("busy", "agent", "gave_up", "none")]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
@pytest.mark.parametrize(
    ("record", "sent_by"),
    [
        ({"depth": 2}, "agent"),
        ({"app": "an-app"}, "program"),
        ({"app": "an-app", "parent_session_key": "the-chat-name"}, "unknown"),
    ],
    ids=["a sub-agent", "an app", "in an app's chat, before a restart"],
)
async def test_who_started_a_sub_agent_is_known_or_unknown(record, sent_by):
    mgr = await _manager_with(_limit(NO_RESET))
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        info = mgr.spawn(SECRET)
        for name, value in record.items():
            setattr(info, name, value)
        await await_until(mgr._tasks[info.id], what="the run ends")
    assert _stops() == [("limit", sent_by, "gave_up", "none")]


@pytest.mark.asyncio
@pytest.mark.usefixtures("healthy_host_memory", "close_subagent_managers")
async def test_a_sub_agent_a_person_starts_in_a_chat_app_is_not_called_an_agents():
    mgr = await _manager_with(_limit(NO_RESET))
    with patch("kiro_crew.subagent.Stats"), patch("kiro_crew.subagent.sel"):
        await spawn_task_reply(SECRET, mgr, "a-chat-app-thread")
        await async_wait_until(lambda: len(_lines()) == 2)
    assert _stops() == [("limit", "unknown", "gave_up", "none")]


# ---- scheduled jobs -----------------------------------------------------------------


class _Jobs:
    """One scheduled job in a real job service; a refused run takes the gateway's failure path."""

    def __init__(self, base: Path) -> None:
        from test_cron_alert_after_failures import _orchestrator

        self.svc = CronService(base_dir=base)
        self.svc._load()
        self.gateway = _orchestrator()
        self.gateway.cron_svc = self.svc
        client = MagicMock()
        client.harness_name = "claude"
        self.gateway.sessions = self.svc._sessions = MagicMock()
        self.gateway.sessions.get_provider.return_value = client

    async def add(self, **schedule: Any) -> Any:
        return await self.svc.add_job_async(name=SECRET, message=SECRET, **schedule)

    async def run(self, exc: AcpError | None = None, trigger: str = "scheduled") -> None:
        from kiro_crew.slack import gateway as gw

        (job,) = self.svc.list_jobs(include_disabled=True)

        async def turn(run: Any) -> None:
            if exc is not None:
                with patch.object(gw, "sel", lambda: MagicMock()):
                    await self.gateway._cron_single_failure(
                        run, exc, f"cron:{run.id}", False, True, False
                    )

        self.svc._on_job = turn
        await self.svc._run_job_isolated(job, self.svc._claim_run(job.id, trigger))


@pytest.mark.asyncio
async def test_a_job_stops_stops_again_and_goes_on_at_its_next_run(tmp_path):
    jobs = _Jobs(tmp_path)
    job = await jobs.add(every_secs=300)
    await jobs.run(_limit())
    (line,) = _lines()
    assert (line["what"], line["sent_by"], line["harness"]) == ("job", "job", "claude")
    assert line["resets_in_min"] == 120 and line["waiting"] == "unknown"
    # A busy service is a stop here at once: a job has no quick tries of its own left.
    await jobs.run(_busy())
    await jobs.run()
    await jobs.run()
    assert _stops() == [
        ("limit", "job", "stopped_again", "next_run"),
        ("busy", "job", "by_itself", "next_run"),
    ]
    assert job.id not in _file().read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_a_job_somebody_runs_by_hand_goes_on_by_hand(tmp_path):
    jobs = _Jobs(tmp_path)
    await jobs.add(every_secs=300)
    await jobs.run(_limit())
    await jobs.run(trigger="manual")
    assert _stops() == [("limit", "job", "run_by_hand", "none")]


@pytest.mark.asyncio
async def test_removing_the_job_ends_its_stop(tmp_path):
    jobs = _Jobs(tmp_path)
    job = await jobs.add(every_secs=300)
    await jobs.run(_limit(NO_RESET))
    assert _stops() == [("limit", "job", None, None)]
    await jobs.svc.remove_job_async(job.id, actor="you", source="dashboard")
    assert _stops() == [("limit", "job", "cancelled", "none")]


@pytest.mark.asyncio
async def test_a_job_that_runs_once_gave_up(tmp_path):
    jobs = _Jobs(tmp_path)
    await jobs.add(at_ts=time.time() + 60)
    await jobs.run(_limit(NO_RESET))
    assert _stops() == [("limit", "job", "gave_up", "none")]
