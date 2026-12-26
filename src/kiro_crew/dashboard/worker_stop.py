"""Why a dispatched worker stands still, when it cannot report that itself.

A worker tells its conductor where it stands with ``work_report``. Two stops take that
away: a turn that ended at a usage limit, and a tool approval nobody has answered. Both
are already in the worker's own chat, as its last row and as an open card, so they are
read there and nothing is stored. The work-ledger probe wakes the conductor once per stop
(:mod:`kiro_crew.probes.work_ledger`), and the ledger reads name it beside ``stale``.

A held turn asks for no early look: the patrol's next tick finds its card. shortcut: that
is one patrol interval late; push from the card's own wait if a conductor needs it sooner.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, NamedTuple

from kiro_crew.dashboard import deferred_approvals, limit_continue
from kiro_crew.dashboard.session_activity import session_activity, session_work_pending
from kiro_crew.dashboard.state import row_mid

logger = logging.getLogger(__name__)

USAGE_LIMIT = "usage_limit"
APPROVAL = "approval"


class WorkerStop(NamedTuple):
    """One stop. *at* comes first, so the newest of several is their ``max``."""

    at: float
    cause: str
    #: The card's own id, or that of the limit row the stop began with. The same stop keeps it.
    id: str
    #: When the limit opens again (ISO), ``""`` when the provider named no time.
    resets_at: str = ""
    #: The worker goes on by itself: its own timed loop, or "Continue automatically" on the card.
    continues: bool = False


def worker_stop(state: Any, session_key: str) -> WorkerStop | None:
    """Why *session_key*'s chat stands still, or ``None`` while it works or just rests.

    In-memory reads only, from any thread. A chat with work running or queued is not at a
    limit; it can still wait at a card, its running turn's or a sub-agent's.
    """
    getter = getattr(state, "get_slot", None)
    if not callable(getter) or not session_key:
        return None
    slot = getter(session_key) or getter(f"dashboard_{session_key}")
    if slot is None:
        return None
    activity = session_activity(state, slot)
    busy = session_work_pending(activity)
    stop = max(_open_cards(state, slot, busy) + ([] if busy else _limit(slot)), default=None)
    if stop is None or busy:
        return stop
    from kiro_crew import ledger_wake
    from kiro_crew.autonudge import get_instance

    prompted = ledger_wake.worker_loop_will_fire(get_instance(), slot.key)
    return stop._replace(continues=prompted or limit_continue.will_resume(slot))


def _open_cards(state: Any, slot: Any, busy: bool) -> list[WorkerStop]:
    """The cards *slot* waits at, each open for as long as a turn waits before it goes on.

    Its own, less those a running turn went on from, and its sub-agents', which are kept
    on *state* and not in the chat.
    """
    mids = {
        slot.approval_instance(request_id)
        for request_id, future in list(slot._approval_futures.items())
        if not (busy and deferred_approvals.is_deferred(slot, request_id, future))
    } - {None}
    rows = [*slot.sidebar_messages(), *deferred_approvals.open_card_rows(slot)] if mids else []
    cards = [(_epoch(row), row_mid(row) or "") for row in rows if row_mid(row) in mids]
    cards += [
        (card["ts"], card["instance"]) for card in state.pending_coordinator_approvals(slot.key)
    ]
    latest = time.time() - deferred_approvals.APPROVAL_FOREGROUND_SECS
    return [WorkerStop(at, APPROVAL, mid) for at, mid in cards if at <= latest]


def _limit(slot: Any) -> list[WorkerStop]:
    """The usage limit *slot*'s last turn ended at, if it did."""
    rows = slot.sidebar_messages()
    meta = limit_continue.usage_limit_row(rows)
    if meta is None:
        return []
    last = next(i for i in reversed(range(len(rows))) if rows[i].get("meta") is meta)
    first = _first_refusal(rows[: last + 1])
    resets = limit_continue.limit_reset_of(rows)
    opens = (
        datetime.fromtimestamp(resets, timezone.utc).isoformat(timespec="seconds") if resets else ""
    )
    name = row_mid(first) or str(_epoch(first))
    return [WorkerStop(_epoch(rows[last]), USAGE_LIMIT, name, opens)]


def _first_refusal(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row the stop began with, of *rows* that end at its newest refusal.

    A retry refused before that row's reset, with no work in between, is no new stop. The
    reset itself is no name: "resets in 2 hours" counts from each refusal, some limits name
    none, and another worker's limit can open at the same moment.
    """
    first: dict[str, Any] | None = None
    for row in rows:
        role = row.get("role")
        if role == "user":
            continue  # a message to the worker is not its work
        if role == "tool" or limit_continue.usage_limit_row([rows[-1], row]) is None:
            first = None  # it worked, met another error, or its chat was switched
        elif role == "error":
            opened = limit_continue.limit_reset_of([first]) if first else None
            if first is None or (opened is not None and opened <= _epoch(row)):
                first = row
    return first or rows[-1]


def _epoch(row: dict[str, Any]) -> float:
    """When *row* was written; an unreadable stamp reads as long ago."""
    return limit_continue._parsed_instant(row.get("ts")) or 0.0


def turn_ended(state: Any, slot: Any) -> None:
    """Have *slot*'s conductor look now, when this turn leaves the chat stopped. Never raises.

    Called while the turn's task still runs, when the chat still counts as working, so the
    look is asked for once that task is done. The tick it brings judges the stop.
    """
    try:
        stopped = deferred_approvals.open_card_rows(slot) or limit_continue.usage_limit_row(
            slot.sidebar_messages()
        )
        if stopped and slot.task is not None:
            loop = asyncio.get_running_loop()
            slot.task.add_done_callback(
                lambda _: loop.run_in_executor(None, _ask_for_a_look, slot.key)
            )
    except Exception:  # noqa: BLE001 - the patrol's next tick finds the stop
        logger.debug("worker stop: no early look for %s", slot.key, exc_info=True)


def _ask_for_a_look(slot_key: str) -> None:
    """Pull the patrol of the board *slot_key* works for forward. Blocking (a file read)."""
    try:
        from kiro_crew import conductor_wake, work_ledger
        from kiro_crew.session_ledger import ledger_key

        binding = work_ledger.read_binding(ledger_key(slot_key))
        if binding is not None:
            conductor_wake.wake_for_undelivered_report(*binding)  # nor could it try to report
    except Exception:  # noqa: BLE001 - as above
        logger.debug("worker stop: no early look for %s", slot_key, exc_info=True)
