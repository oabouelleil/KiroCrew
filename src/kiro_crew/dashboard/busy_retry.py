"""Try a chat again by itself after a busy service ended its turn.

A turn whose quick retries are spent on a passing fault (a throttle, an overload, a lost
connection) ends on a plain error card. With ``agent.busy_retry_enabled`` on, that card
holds one wait, and the chat tries again about 5, 15 and 40 minutes after the first stop,
then gives up. The wait is a kind of :mod:`limit_continue`'s, so it shares that table, its
timer, its last check under the slot's lock and its Cancel. What is its own:

* A try is nobody's message. It has no person's authority and stays out of the
  poisoned-conversation count (``poisoned_escalation``). The chat's count of tries starts
  again only at a finished answer or at a person's own message or Resume (:func:`forget`).
* The same message goes out again only when no attempt of it can have reached the harness.
  In every other case the try continues the turn and says to check what took effect.
* One chat of a provider limit (:func:`scope_fields`) tries first. The others follow at its
  first output, approval or refusal, and after :data:`FIRST_CHAT_SECS` in any case.
* The bell is silent while a try is ahead. It rings when the wait ends without an answer
  and no person ended it.
"""

from __future__ import annotations

import asyncio
import dataclasses
import random
import time
import weakref
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from kiro_crew.acp_backends import backend_to_stored
from kiro_crew.agent_sdk.capabilities import capabilities_of
from kiro_crew.config import load_memo
from kiro_crew.config.loader import KiroCrewConfig
from kiro_crew.dashboard import limit_continue
from kiro_crew.dashboard.chat_utils import (
    _BUSY_SERVICE_RECOVER_MSG,
    SYNTHETIC_RECOVERY_KIND,
    RecoveryPayload,
    RecoveryProvenance,
)
from kiro_crew.dashboard.state import row_mid
from kiro_crew.llm_helpers import acp_error_is_transient

if TYPE_CHECKING:
    from kiro_crew.dashboard.chat_runner import _ChatTurn

#: When each try comes and when the tries end, in seconds after the first stop.
TRY_AFTER_SECS = (5 * 60, 15 * 60, 40 * 60)
WINDOW_SECS = 45 * 60

#: The random part added to a try's time, as a share of it, so that chats which stopped
#: together do not start together.
SPREAD = 0.125
_SPREAD_RNG = random.Random()

#: How long the other chats of a scope wait at most for the one that tries first, and how
#: soon they look again.
FIRST_CHAT_SECS = 120
LOOK_AGAIN_SECS = 5

#: How soon a chat whose sub-agents are still at work is asked again.
SUBAGENTS_SECS = 60

#: On a try's queue entry and its error card: which try it is.
TRY_META_KEY = "busy_try"
#: On the card of the last try, once the tries or the time are used up.
ENDED_META_KEY = "busy_retry_ended"

#: The chat that tries first in each scope, and until when the others wait for it.
_FIRST: dict[str, tuple[str, float]] = {}  # process-cache-ok: a scope's row goes at its answer


def enabled() -> bool:
    """Whether ``agent.busy_retry_enabled`` is on. A config that cannot be read is off."""
    try:
        return load_memo.memoized(
            "agent.busy_retry_enabled",
            KiroCrewConfig.load,
            lambda config: config.agent.busy_retry_enabled,
        )
    except Exception:
        return False


@dataclasses.dataclass(kw_only=True)
class _BusyWait(limit_continue._Armed):
    """One chat's next try."""

    state: Any
    session_key: str
    #: The try's queue entry, with every mark the failed turn's own recovery would carry.
    entry: dict[str, Any]
    scope: str
    number: int
    end: float
    #: The chat's and its session's Stop counts at the card.
    stops: tuple[int, int]
    row_mid: str | None = None
    #: Waits for the first chat or for sub-agents, so the card names no time.
    soon: bool = False

    def on_its_card(self, slot: Any) -> bool:
        return (
            enabled()
            and row_mid(limit_continue.ending_error_row(slot.messages)) == self.row_mid
            and _stop_counts(self.state, slot, self.session_key) == self.stops
        )

    def due(self) -> bool:
        now = time.time()
        if self.resume_at > now:
            return False
        if not self.holds(self.slot()):
            return True  # the chat moved on: the continue finds that too, and none waits for it
        first, until = _FIRST.get(self.scope, (self.key, 0.0))
        held = first != self.key and until > now
        if held and self.end > now:
            self.resume_at = min(now + LOOK_AGAIN_SECS, self.end)
            if not self.soon:
                self.soon = True
                self.state.push_slots_update()
            return False
        if held or now > self.end + limit_continue.WALL_RECHECK_SECS:
            # Its 45 minutes ended while another chat of the limit tries, or while the
            # computer slept: no late try starts, and the bell rings unless the chat is paused.
            could_try = limit_continue._may_continue(self.state, self, self.slot())
            limit_continue.cancel(self.key)
            if could_try:
                self.settled(self.slot(), "too_late")
            self.state.push_slots_update()
            return False
        _FIRST[self.scope] = (self.key, now + FIRST_CHAT_SECS)
        return True

    def continue_args(self) -> dict[str, Any]:
        return {"directive_user_origin": False, "via": "busy_retry", "own_entry": self.entry}

    def settled(self, slot: Any, refusal: str) -> None:
        if refusal:
            free(self.key)
        if refusal in ("limit_continue_moved_on", "slot_not_found") or not self.holds(slot):
            return
        again_at = time.time() + SUBAGENTS_SECS
        if refusal == "slot_subagents_running" and again_at <= self.end:
            again = dataclasses.replace(self, resume_at=again_at, soon=True, firing=False)
            limit_continue.hold(self.state, again)
        elif not slot.running and all(entry is not self.entry for entry in slot._queue):
            ended = SimpleNamespace(state=self.state, slot=slot, session_key=self.session_key)
            _runner()._notify_turn_died(ended, "chat_stopped_error")

    def fields(self) -> dict[str, Any]:
        at = datetime.fromtimestamp(self.resume_at, tz=timezone.utc).isoformat()
        wait = {"at": at, "try": self.number, "of": len(TRY_AFTER_SECS), "soon": self.soon}
        return {"busy_retry": wait}


def _runner() -> Any:
    """``chat_runner``, which gets most of its turn functions at import: no type names them."""
    from kiro_crew.dashboard import chat_runner

    return chat_runner


def try_number(turn: _ChatTurn) -> int:
    """Which automatic try *turn* is, its quick retries included; 0 for any other turn."""
    for entry in getattr(turn, "_queued_entries", ()):
        number = (entry.get("meta") or {}).get(TRY_META_KEY)
        if isinstance(number, int):
            return number
    return 0


def scope_fields(turn: _ChatTurn, exc: BaseException) -> dict[str, str]:
    """Whose limit answered *turn*, in the words of the provider throttle queue RFC."""
    slot = turn.slot
    provider = backend_to_stored(capabilities_of(turn.client).backend)
    asked = turn.state.sessions.allocation_requested_model(turn.session_key)
    model = slot._active_fallback_model or (asked if isinstance(asked, str) else "") or slot.model
    model = model or "auto"
    per_user = getattr(exc, "user_rate_limit", False) is True
    scope = "provider:kiro-user" if per_user else f"provider:{provider}:{model}"
    return {"provider": provider, "model": model, "scope": scope}


def forget(slot: Any) -> None:
    """A finished answer or a person's own act: the next stop counts from one again."""
    slot._busy_tries = None


def cancel(slot: Any) -> bool:
    """End *slot*'s next try, never a limit's wait: a Stop found the chat idle."""
    armed = limit_continue._ARMED.get(slot.key)
    return isinstance(armed, _BusyWait) and limit_continue.cancel(slot.key)


def next_try(turn: _ChatTurn, exc: BaseException) -> tuple[dict[str, Any], _BusyWait | None]:
    """The marks of *turn*'s plain error card, and the wait to :func:`hold` on it, if any."""
    slot, state = turn.slot, turn.state
    free(slot.key)
    if (
        not enabled()
        or not acp_error_is_transient(exc)
        or _runner()._stop_pressed(turn)
        or _runner()._has_user_queued_followup(slot)
        or turn._prompt_depth != 0
        or turn._agent_started
        # A loop comes again by itself, and a failed try would count as its failed round.
        or turn._wake_cycle
        or turn._directive_channel_origin
        or slot._dashboard_card_exempt
        or slot._app
        or turn._crew_log_actor == "app"
        # A one-time replay of another recovery, whose record names its own queue entry.
        or turn._replay
        # A sub-agent's report has its own record of what is still to be delivered.
        or turn._turn_is_completion
    ):
        return {}, None
    now = time.time()
    this_try = try_number(turn)
    first_stop, started = slot._busy_tries or (now, 0)
    if not this_try and now > first_stop + WINDOW_SECS:
        first_stop, started = now, 0  # the tries of an earlier stop are long over
    started = max(started, this_try)
    slot._busy_tries = (first_stop, started)
    end = first_stop + WINDOW_SECS
    spent = started >= len(TRY_AFTER_SECS) or now + TRY_AFTER_SECS[0] > end
    marks: dict[str, Any] = {TRY_META_KEY: this_try} if this_try else {}
    if spent:
        return ({**marks, ENDED_META_KEY: True} if this_try else {}), None
    planned = max(first_stop + TRY_AFTER_SECS[started], now + TRY_AFTER_SECS[0])
    at = now + _runner()._shared_dependency_delay(exc, planned - now, slot_key=slot.key)
    if at > end:
        return marks, None  # the service named a later time than the tries last
    at = min(at + _spread(started), end)
    scope = scope_fields(turn, exc)["scope"]
    if this_try:
        _hold_back_others(scope, slot.key, at)
    wait = _BusyWait(
        key=slot.key,
        slot=weakref.ref(slot),
        reset_at=0.0,
        turns=slot._turns_started,
        resume_at=at,
        loop=asyncio.get_running_loop(),
        state=state,
        session_key=turn.session_key,
        entry=_entry_of(turn, started + 1),
        scope=scope,
        number=started + 1,
        end=end,
        stops=_stop_counts(state, slot, turn.session_key),
    )
    return marks, wait


def hold(turn: _ChatTurn, card: dict[str, Any], wait: _BusyWait) -> None:
    """Start *wait* on the error card *turn* just wrote, which rings no bell meanwhile."""
    turn.died_notice = None
    wait.row_mid = row_mid(card)
    limit_continue.hold(turn.state, wait)


def _entry_of(turn: _ChatTurn, number: int) -> dict[str, Any]:
    """The queue entry of *turn*'s next try, with every mark its own recovery would carry.

    Queued and taken out again with no await between, so nothing is ever held in the queue
    and the entry has the marks ``_queue_recovery`` sets by queue id too.
    """
    content, payload = turn._message_without_merge_cards, RecoveryPayload.ORIGINAL
    provenance = turn._current_recovery_provenance
    # The prompt hooks run just before the send, and their mark rides every quick retry.
    if _runner()._prompt_hooks_ran(turn) or turn._is_synthetic:
        content, payload = _BUSY_SERVICE_RECOVER_MSG, RecoveryPayload.CONTINUATION
        provenance = RecoveryProvenance.TRANSIENT_RETRY
    queued_own_recovery = turn._queued_own_recovery
    _runner()._queue_recovery(
        turn, 0, content, kind=SYNTHETIC_RECOVERY_KIND, payload=payload, provenance=provenance
    )
    turn._queued_own_recovery = queued_own_recovery
    entry = turn.slot.queue_pop(0)
    entry["meta"][TRY_META_KEY] = number
    entry.pop("_directive_user_origin", None)
    entry.pop("_directive_owner_origin", None)
    entry.pop("_directive_teammate_origin", None)
    return entry


def _hold_back_others(scope: str, key: str, at: float) -> None:
    """The first chat was refused: its scope's others wait for its next try, their own unused."""
    for other in limit_continue._ARMED.values():
        if isinstance(other, _BusyWait) and other.scope == scope and other.key != key:
            if other.resume_at < at and not other.firing:
                other.resume_at = min(at + _spread(other.number - 1), other.end)
                other.soon = False


def free(key: str) -> None:
    """Let the others of *key*'s scope go: it answered, was refused or did not start."""
    for scope in [scope for scope, (first, _until) in _FIRST.items() if first == key]:
        del _FIRST[scope]


def _spread(started: int) -> float:
    return _SPREAD_RNG.random() * SPREAD * TRY_AFTER_SECS[started]


def _stop_counts(state: Any, slot: Any, session_key: str) -> tuple[int, int]:
    session_stops = _runner()._session_stop_generation_for(state.sessions, session_key)
    return slot._stop_generation, session_stops
