"""A worker stopped where it cannot report wakes its conductor once, with the cause.

Two stops: a turn that ended at a usage limit, and an approval nobody answered. The turns
here are real ones (``turn_harness``) and the board, the probe and the hold are the real
store's readers. The one narrow exception to
``docs/request-for-change/rfc-wake-on-stop-signal.md``: a turn that ends in silence still
wakes nobody, which has its own tests below.
"""

from __future__ import annotations

import dataclasses
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from conductor_wake_helpers import _service
from turn_harness import Do, Raise, SlotSpec, TurnScript, run_turn

from kiro_crew import autonudge, conductor_wake, ledger_attention, work_ledger
from kiro_crew.acp.client import AcpError
from kiro_crew.acp.types import (
    EVENT_COMPLETE,
    EVENT_PERMISSION_REQUEST,
    EVENT_TEXT_CHUNK,
    STOP_REASON_END_TURN,
    AcpEvent,
)
from kiro_crew.autonudge import NudgeLoop
from kiro_crew.dashboard import limit_continue, worker_stop
from kiro_crew.dashboard.session_activity import session_activity
from kiro_crew.dashboard.worker_stop import WorkerStop
from kiro_crew.monitoring.models import MonitorState
from kiro_crew.probes import work_ledger as probe_module
from kiro_crew.testing.clock import ManualClock

CONDUCTOR = "chat-conductor"
WORKER = "chat-worker"

_SAID = AcpEvent(kind=EVENT_TEXT_CHUNK, text="on with the rest")
_DONE = AcpEvent(kind=EVENT_COMPLETE, stop_reason=STOP_REASON_END_TURN)
_ASK = AcpEvent(
    kind=EVENT_PERMISSION_REQUEST,
    request_id="req-1",
    title="make deploy",
    tool_kind="execute",
    tool_name="shell",
    is_shell=True,
    tool_input="make deploy",
    raw_tool_params={"command": "make deploy"},
    raw_params_trusted=True,
    child_calls_marked=True,
)
#: A reset the provider named, in whole seconds as the wake prints it.
_RESET = float(int(time.time()) + 3600)
_RESET_ISO = datetime.fromtimestamp(_RESET, timezone.utc).isoformat()

LIMIT = WorkerStop(at=2_000_000_000.0, cause="usage_limit", id="row-1", resets_at=_RESET_ISO)
CARD = WorkerStop(at=2_000_000_000.0, cause="approval", id="card-1")


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, _floor_monkeypatch):
    _floor_monkeypatch.setenv("KIROCREW_HOME", str(tmp_path / "home"))
    yield
    for key in list(limit_continue._ARMED):
        limit_continue.cancel(key)


@pytest.fixture
def later(monkeypatch) -> ManualClock:
    """The reader's clock, past the wait a turn gives a card before it goes on."""
    clock = ManualClock(time.time() + 60)
    clock.install(monkeypatch, worker_stop)
    return clock


def _spent(reset_at: float | None = _RESET) -> Raise:
    """The provider refuses the turn: the plan's allowance is spent."""
    error = AcpError("You have hit your limit", transient=False)
    error.usage_limit = True
    error.usage_limit_reset_at = reset_at
    return Raise(error)


def _turn(*events, **script) -> TurnScript:
    """A turn a conductor's message started: no person typed it."""
    return TurnScript(events=events, user_row=False, **script)


async def _run(script: TurnScript, **run):
    return await run_turn(script, slot=SlotSpec(key=WORKER), **run)


def _look(seen: list):
    return lambda ctx: seen.append(worker_stop.worker_stop(ctx.state, WORKER)) or None


async def _after(*events, **run) -> tuple[list, WorkerStop | None]:
    """The rows a turn of *events* left, and the stop read the moment it had ended."""
    seen: list = []
    record = await _run(_turn(_at_its_end(_look(seen)), *events), **run)
    return list(record.window), seen[0]


def _at_its_end(look) -> Do:
    """*look* as the turn ends, before the harness cancels what it left, an open card included."""
    return Do(lambda ctx: ctx.slot.task.add_done_callback(lambda _task: look(ctx)))


async def _wakes(*turns: tuple) -> list[int]:
    """How often the stop after each of *turns*, all in one chat, wakes the conductor."""
    seen: list = []
    script = None
    for events in reversed(turns):
        more = {} if script is None else {"then": script}
        script = _turn(_at_its_end(_look(seen)), *events, **more)
    await _run(script)
    assert len(seen) == len(turns), seen
    return [len(_tick(stop)) for stop in seen]


# -- the stop, read from the chat itself -----------------------------------------------


@pytest.mark.asyncio
async def test_a_turn_that_ended_at_a_limit_names_it_and_its_reset():
    _rows, stop = await _after(_spent())
    assert stop is not None
    assert (stop.cause, stop.resets_at, stop.continues) == ("usage_limit", _RESET_ISO, False)


@pytest.mark.asyncio
async def test_a_limit_whose_reset_nobody_named_has_none():
    _rows, stop = await _after(_spent(reset_at=None))
    assert stop is not None and (stop.cause, stop.resets_at) == ("usage_limit", "")


def _refusal(minute: int) -> dict:
    """The row of a turn refused *minute* minutes in: "resets in 2 hours"."""
    at = datetime(2026, 1, 2, tzinfo=timezone.utc) + timedelta(minutes=minute)
    opens = (at + timedelta(hours=2)).isoformat()
    meta = {"kind": "usage_limit", "mid": f"row-{minute}", "reset_at": opens}
    return {"role": "error", "content": "limit", "ts": at.isoformat(), "meta": meta}


def _began(*rows: dict) -> str:
    """The row that names the stop of a chat with *rows*."""
    [stop] = worker_stop._limit(SimpleNamespace(sidebar_messages=lambda: list(rows)))
    return stop.id


@pytest.mark.parametrize(
    ("between", "began"),
    [
        ({"role": "user", "content": "go on"}, "row-0"),
        ({"role": "assistant", "content": "compacted", "meta": {"kind": "compaction"}}, "row-0"),
        ({"role": "assistant", "content": "one part is done"}, "row-30"),
        ({"role": "tool", "content": "make test"}, "row-30"),
        ({"role": "assistant", "content": "new", "meta": {"kind": "session_switch"}}, "row-30"),
    ],
    ids=["message", "gateway notice", "reply", "tool call", "switched chat"],
)
def test_the_stop_goes_on_until_the_worker_works_or_its_chat_is_switched(between, began):
    assert _began(_refusal(0), between, _refusal(30)) == began


def test_a_limit_that_stays_shut_is_a_new_stop_once_per_told_reset():
    """Each refusal names a later reset, so only the one the stop began with can end it."""
    rows = [_refusal(minute) for minute in range(0, 300, 30)]
    began = [_began(*rows[: count + 1]) for count in range(len(rows))]
    assert began == ["row-0"] * 4 + ["row-120"] * 4 + ["row-240"] * 2


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", [(_SAID, _DONE), (Raise(AcpError("HTTP 503")),)])
async def test_a_silent_turn_end_or_another_error_is_no_stop(later, ending):
    _rows, stop = await _after(*ending)
    assert stop is None


@pytest.mark.asyncio
async def test_a_chat_at_work_again_is_not_at_its_limit():
    """A turn that nobody typed leaves the limit row last while it runs."""
    seen: list = []
    await _run(_turn(_spent(), then=_turn(Do(_look(seen)), _DONE)))
    assert seen == [None]


@pytest.mark.asyncio
async def test_an_open_card_stops_the_worker_once_its_turn_has_ended(later):
    during: list = []
    rows, stop = await _after(_ASK, Do(_look(during)), _SAID, _DONE)
    [card] = [row for row in rows if row["role"] == "permission"]
    assert during == [None], "the turn went on without the answer"
    assert stop is not None and (stop.cause, stop.id) == ("approval", card["meta"]["mid"])


@pytest.mark.asyncio
async def test_a_card_still_in_its_first_seconds_is_no_stop():
    _rows, stop = await _after(_ASK, _DONE)
    assert stop is None


@pytest.mark.asyncio
async def test_a_turn_held_at_its_card_waits_for_the_owner(later):
    """A window the owner chose is waited in full, so the turn itself stands at the card."""
    import asyncio

    seen: list = []

    def soon(ctx):
        asyncio.get_running_loop().call_later(60, lambda: _look(seen)(ctx))

    await _run(_turn(Do(soon), _ASK, _DONE), config={"agent": {"tool_approval_timeout_secs": 300}})
    assert [stop and stop.cause for stop in seen] == ["approval"]


@pytest.mark.asyncio
async def test_a_card_answered_after_its_turn_is_no_stop(later):
    seen: list = []

    def answered(ctx):
        _look(seen)(ctx)
        for future in list(ctx.slot._approval_futures.values()):
            future.set_result("allow")
        _look(seen)(ctx)

    await _run(_turn(_at_its_end(answered), _ASK, _SAID, _DONE))
    assert [stop and stop.cause for stop in seen] == ["approval", None]


@pytest.mark.asyncio
async def test_a_worker_told_to_continue_automatically_goes_on_by_itself():
    seen: list = []

    def armed(ctx):
        limit_continue.arm(ctx.state, ctx.slot, _RESET)
        _look(seen)(ctx)

    await _run(_turn(_spent(), then=_turn(_DONE, setup=armed)))
    assert [(stop.cause, stop.continues) for stop in seen] == [("usage_limit", True)]


@pytest.mark.parametrize(("kind", "goes_on"), [("timed", True), ("held", False), ("watch", False)])
def test_only_a_loop_that_starts_the_next_turn_sends_a_stopped_worker_on(
    monkeypatch, kind, goes_on
):
    """Not a patrol held for a person, nor a ``monitor_watch`` that waits for news."""
    loop = NudgeLoop(id="l1", slot_key=WORKER, message="go on", created_ts=time.time())
    loop.max_cycles, loop.waiting_on_person = 20, kind == "held"
    if kind == "watch":
        loop.max_cycles = 0
        loop.monitor = MonitorState(
            kind="github_pull_request",
            target="owner/repo#123",
            objective="review_ready",
            created_ts=time.time(),
        )
    slot = SimpleNamespace(
        key=WORKER,
        linked_session_key="",
        turn_running=False,
        _approval_futures={},
        sidebar_messages=lambda: [_refusal(0)],
    )
    state = SimpleNamespace(
        get_slot=lambda _key: slot, pending_coordinator_approvals=lambda _key: []
    )
    service = SimpleNamespace(get_by_slot=lambda key: loop if key == WORKER else None)
    monkeypatch.setattr(autonudge, "get_instance", lambda: service)
    assert "automation" in session_activity(state, slot)
    stop = worker_stop.worker_stop(state, WORKER)
    assert stop is not None and stop.continues is goes_on


def test_a_sub_agents_card_counts_while_its_worker_runs(later):
    """It is kept on the state, not in the chat; the newest of two cards names the stop."""
    slot = SimpleNamespace(
        key=WORKER, linked_session_key="", turn_running=True, _approval_futures={}
    )
    now = later.time()
    cards = [{"ts": now - 90, "instance": "old"}, {"ts": now - 60, "instance": "new"}]
    state = SimpleNamespace(
        get_slot=lambda key: slot if key == WORKER else None,
        pending_coordinator_approvals=lambda key: cards if key == WORKER else [],
    )
    stop = worker_stop.worker_stop(state, WORKER)
    assert stop == WorkerStop(at=now - 60, cause="approval", id="new")
    cards.clear()
    assert worker_stop.worker_stop(state, WORKER) is None
    assert worker_stop.worker_stop(state, "chat-gone") is None
    assert worker_stop.worker_stop(None, WORKER) is None


# -- the early look ----------------------------------------------------------------------


def _bound(status: str = "", *, instance: str = "") -> str:
    work_ledger.ensure_conductor(CONDUCTOR, goal="ship it")
    item_id = str(
        work_ledger.apply_conductor_action(
            CONDUCTOR, "create", title="port the gate", acceptance={"kind": "human_approval"}
        )["item"].item_id
    )
    work_ledger.apply_conductor_action(
        CONDUCTOR, "bind", item_id=item_id, worker_session_key=WORKER
    )
    if status:
        work_ledger.apply_worker_report(CONDUCTOR, item_id, status=status, summary="said")
    return item_id


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ending", "cause"),
    [
        ((_spent(),), "usage_limit"),
        ((_ASK, _DONE), "approval"),
        ((_SAID, _DONE), ""),
        ((Raise(AcpError("HTTP 503")),), ""),
    ],
    ids=["limit", "card", "silent", "other-error"],
)
async def test_only_a_turn_that_left_its_worker_stopped_asks_for_a_look(
    later, monkeypatch, ending, cause
):
    """The look comes after the turn is over: only then does the chat count as idle."""
    item_id, state, looks = _bound(), [], []

    def looked(*board):
        stop = worker_stop.worker_stop(state[0], WORKER)
        looks.append((board, stop and stop.cause))

    monkeypatch.setattr(conductor_wake, "wake_for_undelivered_report", looked)
    await _run(_turn(*ending, setup=lambda ctx: state.append(ctx.state)))
    assert looks == ([((CONDUCTOR, item_id), cause)] if cause else [])


@pytest.mark.asyncio
async def test_a_stopped_chat_nobody_dispatched_asks_nobody(monkeypatch):
    looks: list = []
    monkeypatch.setattr(conductor_wake, "wake_for_undelivered_report", lambda *b: looks.append(b))
    await _run(_turn(_spent()))
    assert looks == []


# -- whose word covers the stop ------------------------------------------------------------


def _item(**fields) -> work_ledger.WorkItem:
    known = {"item_id": "it_abcd1234", "worker_session_key": WORKER, "created_at": "x"}
    return dataclasses.replace(work_ledger.WorkItem.from_dict({**known, "title": "t"}), **fields)


#: One second before and after the stops above.
_BEFORE = datetime.fromtimestamp(LIMIT.at - 1, timezone.utc).isoformat()
_AFTER = datetime.fromtimestamp(LIMIT.at + 1, timezone.utc).isoformat()


@pytest.mark.parametrize(
    ("fields", "told"),
    [
        ({}, True),
        ({"status": "progress", "last_report_at": _AFTER}, True),
        ({"status": "blocked", "last_report_at": _AFTER}, False),
        ({"status": "blocked", "last_report_at": _BEFORE}, True),
        ({"status": "question", "last_report_at": _AFTER, "decided_at": _AFTER}, True),
        ({"status": "done", "last_report_at": _BEFORE}, False),
        ({"status": "done", "last_report_at": _BEFORE, "decided_at": _BEFORE}, True),
        ({"status": "done", "last_report_at": _BEFORE, "verdict": "fail"}, True),
        ({"state": "accepted"}, False),
        ({"worker_instance_id": "peer"}, False),
    ],
)
def test_a_report_that_covers_the_stop_is_not_told_twice(fields, told):
    found = work_ledger.unreported_stop(_item(**fields), lambda _key: LIMIT)
    assert found == (LIMIT if told else None)


def test_a_reader_that_fails_or_is_missing_knows_of_no_stop():
    def broken(_key):
        raise RuntimeError("table torn")

    assert work_ledger.unreported_stop(_item(), broken) is None
    assert work_ledger.unreported_stop(_item(), None) is None


# -- the wake ------------------------------------------------------------------------------


def _ctx() -> SimpleNamespace:
    return SimpleNamespace(
        message=json.dumps({"conductor": CONDUCTOR}), job=SimpleNamespace(id="loop-1")
    )


def _tick(stop: WorkerStop | None) -> list[str]:
    """What one patrol tick wakes the conductor for."""
    probe = probe_module.WorkLedgerProbe(worker_stop=lambda _key: stop)
    probe.identity(_ctx())
    return [found.brief for found in probe.observe(_ctx()).observations]


@pytest.mark.parametrize(
    ("stop", "said"),
    [
        (LIMIT, f"cause=usage_limit resets={_RESET_ISO}"),
        (LIMIT._replace(resets_at=""), "cause=usage_limit resets=unknown"),
        (CARD, "cause=approval"),
    ],
    ids=["reset", "no-reset", "approval"],
)
def test_a_stop_wakes_the_conductor_once_with_its_cause(monkeypatch, stop, said):
    item_id = _bound("progress")
    line = f"[work-ledger wake] item={item_id} reason=worker_stopped {said} last_status=progress"
    assert _tick(stop) == [line]
    assert _tick(stop) == []
    # Quiet past the window as well: the same stop is not told again as a stall.
    monkeypatch.setattr(work_ledger, "is_stale", lambda *_a, **_kw: True)
    assert _tick(stop) == []
    assert _tick(stop._replace(id="another")) == [line], "a new stop is news"
    assert "reason=stall" in _tick(None)[0], "with no stop the silence is a stall as before"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resets",
    [(_RESET,) * 3, (_RESET, _RESET + 40, _RESET + 80), (None,) * 3],
    ids=["one time", "so many hours from now", "none"],
)
async def test_a_retry_refused_at_the_same_limit_wakes_nobody_again(resets):
    _bound("progress")
    assert await _wakes(*[(_spent(reset),) for reset in resets]) == [1, 0, 0]


@pytest.mark.asyncio
async def test_a_limit_met_after_the_told_reset_or_after_some_work_is_told_again():
    _bound("progress")
    opened = _spent(time.time() - 60)
    assert await _wakes((opened,), (_spent(),), (_SAID, _DONE), (_spent(),)) == [1, 1, 0, 1]


@pytest.mark.asyncio
async def test_the_next_worker_at_the_same_limit_is_told_too():
    """Two chats on one plan name the same reset."""
    item_id = _bound("progress")
    first, second = [(await _after(_spent()))[1] for _ in range(2)]
    assert first.resets_at == second.resets_at
    assert [len(_tick(first)) for _ in range(2)] == [1, 0]
    work_ledger.apply_local_release(CONDUCTOR, item_id, worker_session_key=WORKER)
    work_ledger.apply_conductor_action(
        CONDUCTOR, "bind", item_id=item_id, worker_session_key="chat-next"
    )
    assert len(_tick(second)) == 1


def test_a_card_told_before_is_not_told_again_once_a_newer_one_is_answered():
    _bound("progress")
    older, newer, newest = [CARD._replace(id=mid) for mid in ("a", "b", "c")]
    told = [len(_tick(stop)) for stop in (older, newer, older, newest, older)]
    assert told == [1, 1, 0, 1, 0]


def test_a_worker_that_goes_on_by_itself_wakes_nobody(monkeypatch):
    _bound("progress")
    monkeypatch.setattr(work_ledger, "is_stale", lambda *_a, **_kw: True)
    assert _tick(LIMIT._replace(continues=True)) == []


def test_a_silent_worker_still_wakes_nobody():
    """The ruling behind the wake: a turn that ended and said nothing is not a stop."""
    _bound("progress")
    assert _tick(None) == []


def test_a_stop_after_the_question_ends_the_hold_once():
    """A patrol that waits on a person looks again for a worker that stopped since."""
    item_id = _bound()
    work_ledger.apply_worker_report(
        CONDUCTOR, item_id, status="blocked", summary="x", reason="needs_human"
    )

    def held(stop):
        return probe_module.person_wait_fingerprint(CONDUCTOR, worker_stop=lambda _key: stop)

    waiting = held(None)
    assert waiting
    stopped = held(CARD)
    assert stopped not in (None, waiting) and held(CARD) == stopped
    assert held(CARD._replace(continues=True)) == waiting


# -- where a conductor reads it ----------------------------------------------------------------


def test_the_board_read_names_the_stop_beside_the_other_flags(monkeypatch):
    from kiro_crew.dashboard.handlers import work_ledger_read as reads

    item = work_ledger.read_work_item(CONDUCTOR, _bound("progress"))
    state = SimpleNamespace(get_slot=lambda _key: None)

    def row(stop):
        monkeypatch.setattr(reads, "worker_stop", lambda _state, _key: stop)
        return reads._row_with_flags(state, item, conductor_alive=True, patrolled=True)["stopped"]

    limit = {"cause": "usage_limit", "resets_at": _RESET_ISO, "continues": False}
    assert row(LIMIT) == limit
    assert row(CARD._replace(continues=True)) == {
        "cause": "approval",
        "resets_at": None,
        "continues": True,
    }
    assert row(None) is None
    assert "stopped" in reads._COMPACT_ROW_FIELDS


def test_the_needs_you_list_names_the_stop_until_it_ends():
    item_id = _bound("progress")

    def listed(stop):
        found = ledger_attention.rows(
            CONDUCTOR, running=lambda _k: False, closed=lambda _k: False, stop_of=lambda _k: stop
        )
        return ledger_attention.render(found, titles=False)

    now = LIMIT._replace(at=time.time() - 120)
    line = f"- {item_id} stopped 2m cause=usage_limit resets={_RESET_ISO} status=progress"
    assert line in listed(now)
    assert listed(now._replace(continues=True)) == ""
    assert listed(None) == ""


# -- the wiring --------------------------------------------------------------------------------


async def _turns_after(home, monkeypatch, *stops) -> tuple[list[int], str]:
    """One patrol tick of the real service for each stop: how many turns the conductor has had
    after each, and the ``[needs you]`` list of the last."""
    monkeypatch.setenv("KIROCREW_AUTONUDGE", "1")
    now: list = [None]
    fired: list = []

    async def on_fire(loop) -> bool:
        fired.append(loop.slot_key)
        return True

    svc = _service(home, on_fire=on_fire, worker_stop=lambda _key: now[0])
    loop = await svc.add(CONDUCTOR, "patrol", idle_secs=3600, watch="work-ledger")
    svc._arm_timer = lambda *_a, **_k: None  # type: ignore[method-assign]
    try:
        counts = []
        for stop in stops:
            now[0] = stop
            await svc._timer(loop, delay=0.0)
            counts.append(len(fired))
        return counts, ledger_attention.block_for(CONDUCTOR, titles=False, service=svc)
    finally:
        svc.stop()


@pytest.mark.asyncio
async def test_a_stop_costs_the_conductor_one_turn_and_a_silent_worker_none(tmp_path, monkeypatch):
    item_id = _bound("progress")
    counts, listed = await _turns_after(tmp_path / "an", monkeypatch, None, LIMIT, LIMIT)
    assert counts == [0, 1, 1]
    assert f"{item_id} stopped" in listed


@pytest.mark.asyncio
async def test_a_patrol_that_rests_for_a_person_takes_one_turn_for_a_stop(tmp_path, monkeypatch):
    """The question itself is one turn; then every item waits on a person until the stop."""
    item_id = _bound()
    work_ledger.apply_worker_report(
        CONDUCTOR, item_id, status="blocked", summary="x", reason="needs_human"
    )
    work_ledger.apply_ask_record(CONDUCTOR, item_id, what="a token")
    stops = (None, None, CARD, CARD, CARD._replace(id="newer"), CARD)
    counts, _listed = await _turns_after(tmp_path / "an", monkeypatch, *stops)
    assert counts == [1, 1, 2, 2, 3, 3]
