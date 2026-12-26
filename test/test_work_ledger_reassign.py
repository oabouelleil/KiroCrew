"""``bind`` with ``replaces`` moves an open item to another worker.

The item names one worker at any moment. The former one is told that its item went to
another session, and nothing it reports, or that is reported for it, is written on the
item. Only a session the conductor created itself can take an item this way.

Real routes over a real store in a temporary data home.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
import work_ledger_projection_helpers
from test_remote_dispatch_hub_ingest import fold_recorded
from test_work_ledger_name_back import _brief, _ledger_files
from work_ledger_projection_helpers import (
    _SLOTS,
    ACCEPTANCE,
    CONDUCTOR,
    WORKER,
    _board,
    _record,
    _report,
    _req,
    _Slot,
)

from kiro_crew import mcp_core, mcp_work
from kiro_crew import work_ledger as wl
from kiro_crew import work_ledger_writes
from kiro_crew.dashboard import session_managers
from kiro_crew.dashboard.handlers import crew_workers
from kiro_crew.dashboard.handlers import work_ledger as routes
from kiro_crew.dashboard.handlers import work_ledger_worker as worker_routes
from kiro_crew.dashboard.memory_guard_report import record_guard_report
from kiro_crew.probes.work_ledger import WorkLedgerProbe
from kiro_crew.testing.wait import async_wait_until, await_until

_isolated = work_ledger_projection_helpers._isolated
recorded = work_ledger_projection_helpers.recorded

NEXT = "chat-9-next"
THIRD = "chat-9-third"
PROGRESS = {"status": "progress", "summary": "half way"}
DONE = {"status": "done", "summary": "all", "artifacts": {"tests": "ok"}}


async def _open_item() -> str:
    """An item bound to WORKER, and two more sessions its conductor created."""
    item_id = await _board()
    for key in (NEXT, THIRD):
        _SLOTS[key] = _Slot(created_by=CONDUCTOR)
    return item_id


async def _another_item() -> str:
    status, body = await _record(
        CONDUCTOR, {"action": "create", "title": "item two", "acceptance": ACCEPTANCE}
    )
    assert status == 200, body
    return body["item"]["item_id"]


async def _move(
    item_id: str, worker: str = NEXT, replaces: str | None = WORKER, caller: str = CONDUCTOR
) -> tuple[int, dict[str, Any]]:
    body = {"action": "bind", "item_id": item_id, "worker_session_key": worker}
    return await _record(caller, body if replaces is None else {**body, "replaces": replaces})


def _move_in_the_store(item_id: str) -> None:
    wl.apply_conductor_action(
        CONDUCTOR, "bind", item_id=item_id, worker_session_key=NEXT, replaces=WORKER
    )


def _item(item_id: str) -> wl.WorkItem:
    item = wl.read_work_item(CONDUCTOR, item_id)
    assert item is not None
    return item


@pytest.mark.asyncio
async def test_the_new_worker_gets_the_item_with_what_the_former_one_left_on_it(recorded):
    item_id = await _open_item()
    stopped = {"status": "blocked", "reason": "needs_human", "summary": "at the limit"}
    assert (await _report(WORKER, {**stopped, "artifacts": {"branch": "feat/x"}}))[0] == 200

    status, body = await _move(item_id)

    assert status == 200, body
    item = _item(item_id)
    assert (item.worker_session_key, item.status, item.reason) == (NEXT, None, None)
    assert (item.summary, item.artifacts) == ("at the limit", {"branch": "feat/x"})
    folded = fold_recorded(recorded)["items"][item_id]
    assert (folded["worker_session_key"], folded.get("status")) == (NEXT, None)
    assert (await _brief(NEXT))[1]["brief"]["item_id"] == item_id
    assert (await _report(NEXT, dict(PROGRESS)))[0] == 200
    assert _item(item_id).summary == "half way"


@pytest.mark.asyncio
@pytest.mark.parametrize("replaces", [None, THIRD, NEXT], ids=["omitted", "a third", "the new one"])
async def test_a_bind_that_does_not_name_the_current_worker_moves_nothing(recorded, replaces):
    item_id = await _open_item()
    before, appends = _ledger_files(), len(recorded)
    status, body = await _move(item_id, replaces=replaces)
    assert (status, body["code"]) == (409, "already_bound"), body
    assert WORKER in body["error"]
    assert _ledger_files() == before and len(recorded) == appends


@pytest.mark.asyncio
async def test_replaces_needs_a_bind_and_a_worker_to_replace(recorded):
    item_id = await _open_item()
    status, body = await _move(await _another_item())
    assert (status, body["code"], body["field"]) == (400, "invalid_value", "replaces"), body
    status, body = await _record(
        CONDUCTOR, {"action": "decide", "item_id": item_id, "decision": "go", "replaces": WORKER}
    )
    assert status == 400 and "replaces" in body["error"], body


@pytest.mark.asyncio
@pytest.mark.parametrize("creator", ["", "chat-9-someone", "handed over"])
async def test_only_a_session_the_conductor_created_takes_an_item(recorded, monkeypatch, creator):
    item_id = await _open_item()
    slot = _SLOTS[NEXT] = _Slot(created_by=creator and "chat-9-someone")
    if creator == "handed over":
        slot.key = NEXT  # type: ignore[attr-defined]
        held = {NEXT: {"manager": CONDUCTOR, "tab": "", "bind": True}}
        monkeypatch.setattr(session_managers, "load", lambda: held)
        assert session_managers.bind_holder(slot) == CONDUCTOR
    before = _ledger_files()
    status, body = await _move(item_id)
    assert (status, body["code"]) == (403, "worker_not_owned"), body
    assert _ledger_files() == before


@pytest.mark.asyncio
async def test_a_closed_item_and_a_crews_item_stay_where_they_are(recorded):
    item_id, crews = await _open_item(), await _another_item()
    wl.apply_remote_bind(CONDUCTOR, crews, worker_session_key=WORKER, worker_instance_id="crew-x")
    status, body = await _move(crews)
    assert (status, body["code"]) == (409, "already_bound") and "action=retire" in body["error"]
    close = {"action": "close", "item_id": item_id, "state": "abandoned"}
    assert (await _record(CONDUCTOR, close))[0] == 200
    assert (await _move(item_id))[1]["code"] == "item_closed"
    assert _item(item_id).worker_session_key == _item(crews).worker_session_key == WORKER


@pytest.mark.asyncio
async def test_a_worker_moves_no_item_of_its_conductor(recorded):
    item_id = await _open_item()
    assert (await _move(item_id, caller=WORKER))[0] >= 400
    # With a ledger and a session of its own it still reaches only its own items.
    assert (await _record(WORKER, {"action": "goal", "goal": "mine", "round": 1}))[0] == 200
    _SLOTS[THIRD] = _Slot(created_by=WORKER)
    status, body = await _move(item_id, worker=THIRD, caller=WORKER)
    assert (status >= 400, body["code"]) == (True, "unknown_item"), body
    assert _item(item_id).worker_session_key == WORKER


@pytest.mark.asyncio
@pytest.mark.parametrize("closed", [False, True], ids=["open", "closed since"])
async def test_the_former_worker_is_told_its_item_went_to_another_session(recorded, closed):
    item_id = await _open_item()
    assert (await _move(item_id))[0] == 200
    if closed:
        close = {"action": "close", "item_id": item_id, "state": "abandoned"}
        assert (await _record(CONDUCTOR, close))[0] == 200
    before, appends = _ledger_files(), len(recorded)
    answers = [await _brief(WORKER)]
    answers += [await _report(WORKER, dict(report)) for report in (PROGRESS, DONE)]
    for status, body in answers:
        assert (status, body["code"]) == (403, "item_reassigned"), body
        assert "another session" in body["error"] and "Stop working" in body["error"]
    assert _ledger_files() == before and len(recorded) == appends


@pytest.mark.asyncio
async def test_a_report_that_waits_behind_the_move_is_refused(recorded):
    item_id = await _open_item()
    async with routes._board_lock(CONDUCTOR):
        report = asyncio.ensure_future(_report(WORKER, dict(PROGRESS)))
        lock = routes._BOARD_LOCKS._locks[CONDUCTOR][0]
        await async_wait_until(lambda: report.done() or bool(lock._waiters))
        assert not report.done()
        _move_in_the_store(item_id)
    status, body = await await_until(report, what="the report")
    assert (status, body["code"]) == (403, "item_reassigned"), body
    assert _item(item_id).status is None


@pytest.mark.asyncio
@pytest.mark.parametrize("seam", ["after its first check", "right before its write"])
async def test_a_move_in_the_middle_of_a_report_refuses_it(recorded, monkeypatch, seam):
    item_id = await _open_item()
    owner, name = {
        "after its first check": (routes, "_acting_unit"),
        "right before its write": (wl, "apply_worker_report"),
    }[seam]
    real = getattr(owner, name)

    def moved_meanwhile(*args: Any, **kwargs: Any) -> Any:
        _move_in_the_store(item_id)
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, name, moved_meanwhile)
    status, body = await _report(WORKER, dict(PROGRESS))
    assert (status, body["code"]) == (403, "item_reassigned"), body
    assert (_item(item_id).worker_session_key, _item(item_id).status) == (NEXT, None)


@pytest.mark.asyncio
async def test_a_stop_between_the_two_writes_leaves_the_former_worker_in_charge(recorded):
    item_id = await _open_item()
    work_ledger_writes._write_binding(NEXT, CONDUCTOR, item_id)  # and the item write never ran
    assert (await _report(WORKER, dict(PROGRESS)))[0] == 200
    assert (await _report(NEXT, dict(PROGRESS)))[1]["code"] == "not_bound"
    assert (await _move(item_id))[0] == 200
    assert _item(item_id).worker_session_key == NEXT


@pytest.mark.asyncio
async def test_a_move_the_crew_log_does_not_take_is_undone(recorded, monkeypatch):
    item_id = await _open_item()
    before = _ledger_files()
    monkeypatch.setattr(routes.crew_log_emit, "on_work_recorded", lambda unit, data: False)
    assert (await _move(item_id))[0] >= 400
    assert _ledger_files() == before


@pytest.mark.asyncio
async def test_two_moves_at_once_leave_one_owner(recorded):
    item_id = await _open_item()
    answers = await asyncio.gather(_move(item_id, NEXT), _move(item_id, THIRD))
    assert sorted(status for status, _body in answers) == [200, 409], answers
    winner, loser = (NEXT, THIRD) if answers[0][0] == 200 else (THIRD, NEXT)
    assert _item(item_id).worker_session_key == winner
    assert wl.read_binding(winner) == (CONDUCTOR, item_id) and wl.read_binding(loser) is None


@pytest.mark.asyncio
async def test_the_reply_warns_only_while_the_former_chat_is_open(recorded):
    item_id = await _open_item()
    status, body = await _move(item_id, replaces=f"dashboard_{WORKER}")
    assert status == 200 and WORKER in body["warning"] and "session_close" in body["warning"]
    del _SLOTS[NEXT]
    status, body = await _move(item_id, worker=THIRD, replaces=NEXT)
    assert status == 200 and "warning" not in body, body


@pytest.mark.asyncio
async def test_a_move_reaches_no_chat_and_no_approval(recorded):
    """On the dashboard's state it calls what a first bind calls, and nothing else."""
    item_id, second = await _open_item(), await _another_item()

    async def calls(body: dict[str, Any]) -> set[str]:
        request = _req("POST", "/api/work-ledger/record", body=body, sk=CONDUCTOR)
        response = await routes.api_work_ledger_record(request)
        assert response.status == 200, response.text
        return {name for name, _args, _kwargs in request.app["state"].mock_calls}

    first = await calls({"action": "bind", "item_id": second, "worker_session_key": THIRD})
    move = {"action": "bind", "item_id": item_id, "worker_session_key": NEXT, "replaces": WORKER}
    assert await calls(move) == first


@pytest.mark.asyncio
async def test_the_former_worker_can_take_another_item(recorded):
    item_id = await _open_item()
    assert (await _move(item_id))[0] == 200
    second = await _another_item()
    assert (await _move(second, worker=WORKER, replaces=None))[0] == 200
    assert (await _brief(WORKER))[1]["brief"]["item_id"] == second


@pytest.mark.asyncio
async def test_what_happens_in_the_former_chat_is_not_put_on_the_item(recorded):
    """Neither the memory guard's report nor a person's message to the former worker."""
    item_id = await _open_item()
    assert (await _move(item_id))[0] == 200
    state = _req("GET", "/", sk=CONDUCTOR).app["state"]
    before, appends = _ledger_files(), len(recorded)
    assert await record_guard_report(state, WORKER, "stopped pytest") == ""
    assert _ledger_files() == before and len(recorded) == appends
    assert crew_workers._worker_item(CONDUCTOR, WORKER, frozenset()) == ("", "")
    assert crew_workers._worker_item(CONDUCTOR, NEXT, frozenset()) == (CONDUCTOR, item_id)
    assert await record_guard_report(state, NEXT, "stopped pytest") == item_id


@pytest.mark.asyncio
@pytest.mark.parametrize("moves", [False, True], ids=["stays", "moves meanwhile"])
async def test_a_message_typed_while_the_item_moves_is_not_put_on_it(recorded, monkeypatch, moves):
    item_id = await _open_item()

    def unit(*_args: Any) -> str:
        if moves:
            _move_in_the_store(item_id)
        return "unit:steer"

    monkeypatch.setattr(worker_routes, "_steer_unit", unit)
    state = _req("GET", "/", sk=CONDUCTOR).app["state"]
    got = await crew_workers.person_steer(state, CONDUCTOR, WORKER, "use the other branch")
    steers = [event for event in wl.read_events(CONDUCTOR, item_id) if event.kind == "steer"]
    assert (got["ledger_event"], len(steers)) == ((None, 0) if moves else (item_id, 1)), got


def _tick() -> list[str]:
    """What one patrol tick wakes the conductor for."""
    ctx = SimpleNamespace(
        message=json.dumps({"conductor": CONDUCTOR}), job=SimpleNamespace(id="loop-1")
    )
    probe = WorkLedgerProbe()
    probe.identity(ctx)
    return [found.brief for found in probe.observe(ctx).observations]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reporting",
    [(), (WORKER,), (WORKER, NEXT, THIRD)],
    ids=["nobody reports", "the first reports", "each reports"],
)
async def test_the_silence_of_each_worker_is_told_once(recorded, monkeypatch, reporting):
    """Also when the new worker gets no further than the one before it."""
    monkeypatch.setattr(wl, "is_stale", lambda *_args, **_kwargs: True)
    item_id = await _open_item()
    told = []
    for worker, former in ((WORKER, None), (NEXT, WORKER), (THIRD, NEXT)):
        if former:
            assert (await _move(item_id, worker, former))[0] == 200
        if worker in reporting:
            assert (await _report(worker, {**PROGRESS, "summary": worker}))[0] == 200
        told += [sum("reason=stall" in brief for brief in _tick()) for _ in range(2)]
    assert told == [1, 0] * 3


@pytest.mark.asyncio
async def test_a_wait_not_read_before_the_move_and_the_new_workers_own_are_both_told(recorded):
    item_id = await _open_item()
    waits = {"status": "blocked", "reason": "needs_human"}
    assert (await _report(WORKER, {**waits, "summary": "at the limit"}))[0] == 200
    assert (await _move(item_id))[0] == 200
    assert ["status=blocked" in brief for brief in _tick()] == [True]
    assert (await _report(NEXT, {**waits, "summary": "at the same limit"}))[0] == 200
    assert ["status=blocked" in brief for brief in _tick()] == [True]


def test_the_tool_sends_replaces_and_prints_the_warning(monkeypatch):
    sent: dict[str, Any] = {}

    def post(path: str, body: dict | None = None, **_kwargs: Any) -> dict[str, Any]:
        sent.update(body or {})
        item = {"item_id": "it_00000001", "state": "open"}
        return {"ok": True, "action": "bind", "item": item, "warning": "still open"}

    monkeypatch.setattr(mcp_core, "_resolve_session_key_strict", lambda: CONDUCTOR)
    monkeypatch.setattr(mcp_work, "_post", post)
    move = {"action": "bind", "item_id": "it_00000001", "worker_session_key": NEXT}
    reply = mcp_work._call_tool_inner("work_ledger_record", {**move, "replaces": WORKER})
    assert sent["replaces"] == WORKER
    assert reply.endswith("Warning: still open")
