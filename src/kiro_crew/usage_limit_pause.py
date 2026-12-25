"""What Kiro Crew does when a usage limit runs out mid-turn.

A spent usage limit (``AcpError.usage_limit``) whose reset is known is a wait,
not a failure: the same request succeeds after the reset, and every request
before it fails the same way. This module is the one rule every surface follows
(spec: ``docs/system-specs/common/error-handling.md``, "Usage limit mid-turn"):

1. The turn that met the limit ends with its usage-limit row, as before. The
   chat's "continue after the reset" stays the person's opt-in
   (``dashboard/limit_continue.py``).
2. A Crew sub-agent (``spawn_run``) and a TaskRunner step wait on ONE dependency
   scope per plan, :func:`limit_scope`, until the reset, then resume
   (``taskq/adapters/acp_provider``).
3. A scheduled agent job's run is not counted toward auto-pause; its next run
   waits for the reset; the bell rings once per window, not once per job
   (``kiro_crew.usage_limit_cron_hold``).
4. Background passes (consolidation, the chat title, tips, suggestions) that would
   run on that plan send nothing until the reset (:func:`hold_in_force`).
5. Failover wins: a run whose ``agent.acp_failover`` chain moves it to another
   backend hops there instead of waiting.

A limit pauses the work of its own plan only (:func:`limit_plan`): each harness is one
plan, except that Kiro CLI and Kiro Agent share the Kiro account's. The error names its
harness (``AcpError.usage_limit_backend``). When a limit or a caller names none, nothing
tells whose limit it is, so the hold counts for every harness.

The reset is the error's own "resets ..." clause when it has one. A Kiro 402
(``AcpError.kiro_usage_limit``) has none: it names neither its window nor its
reset, so the raise path asks for a usage refresh (:func:`request_usage_refresh`),
and the reset is the latest reset among the spent windows of the newest
GetUsageLimits reading (:func:`note_usage_windows`). A limit with no known reset
keeps the plain stop: :func:`limit_reset_at` answers ``None``. A usage bar at
100% never stops anything by itself: only a 402 does.

The hold, the notice and the windows are this process's memory. shortcut: a
gateway restart forgets them, so the first request after a restart meets the
limit once more and records it again; persist them if that one request ever
matters. A cron run, a sub-agent, a TaskRunner step, a workflow agent call and a
consolidation pass read usage once before they decide (:func:`resolve_reset`,
through the dashboard's own refresh), and callers that meet the limit together share
that read; a process with no dashboard reads none, so its request keeps the plain
stop. The chat's error card waits for the same read, at most
:data:`CHAT_RESOLVE_SECS`.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Final

from kiro_crew.limit_reset import MAX_RESET_AHEAD_SECS
from kiro_crew.usage_limit_contract import UsageWindowReading, spent_reset_at

logger = logging.getLogger(__name__)

#: The dependency scope a Crew sub-agent or TaskRunner step waits on for a spent limit
#: whose harness is not known; :func:`limit_scope` adds the plan when it is. The
#: allowance is the account's, not one model's.
SCOPE: Final[str] = "provider:usage_limit"
#: The plan both Kiro harnesses spend.
_KIRO_PLAN: Final[str] = "kiro"

#: Two resets this close are the same window (one bell, not one per job).
_SAME_WINDOW_SECS: Final[float] = 60.0

#: How long after a Kiro 402 a reading's spent window still holds background
#: passes: two of the dashboard's usage refresh intervals.
_LIMIT_MET_SECS: Final[float] = 1200.0

_lock = threading.Lock()
#: By plan (:func:`limit_plan`); ``None`` holds a limit whose harness is not known.
_hold_until: dict[str | None, float] = {}
_noticed_reset: dict[str | None, float] = {}
_windows: tuple[UsageWindowReading, ...] = ()
_refresh_requested = False
_limit_met_at: float | None = None
_account: tuple[str | None, ...] | None = None
#: The account scheduled jobs' saved holds are judged against (:func:`usage_hold_ends`):
#: the tag of the last account a reading named, "" before the first, :data:`_LEFT` once
#: that account was left and no reading named the next.
_hold_account = ""
_LEFT: Final[str] = "left"
_TAG_SALT: Final[bytes] = b"kiro-crew usage hold account"
#: Near two milliseconds, for each name in a usage reading (the count of an API key's digest).
_TAG_ROUNDS: Final[int] = 10_000
#: When every window the newest reading with windows shows spent has reset, 0.0 with none
#: spent; ``None`` before such a reading of this account.
_spent_until: float | None = None
_refresher: Callable[[], Awaitable[object]] | None = None
_refreshing: set[asyncio.Future[object]] = set()

#: The longest a caller waits for :func:`resolve_reset`'s reading: the usage
#: client's own deadline for one read.
_RESOLVE_SECS: Final[float] = 30.0
#: The same wait for a chat, whose error card waits on it: shorter, as a person watches.
CHAT_RESOLVE_SECS: Final[float] = 10.0


def limit_plan(backend: object) -> str | None:
    """The plan harness *backend* spends, which its holds and waits are kept by; ``None`` unknown.

    Kiro CLI and Kiro Agent spend the one Kiro account whose usage this process reads.
    Every other harness signs in on its own. shortcut: two sign-ins on one harness share
    its plan here, as no error names its account; split them once one does.
    """
    if not isinstance(backend, str):
        return None
    # lazy: acp imports this module
    from kiro_crew.acp_backends import ACP_BACKEND_KAS, ACP_BACKEND_KIRO

    return _KIRO_PLAN if backend in (ACP_BACKEND_KIRO, ACP_BACKEND_KAS) else backend


def limit_scope(plan: str | None) -> str:
    """The dependency scope work on *plan* waits on: :data:`SCOPE`, with the plan when known."""
    return f"{SCOPE}:{plan}" if plan else SCOPE


def is_limit_scope(scope: str) -> bool:
    """Whether *scope* is a wait for a usage limit's reset, on any plan."""
    return scope == SCOPE or scope.startswith(f"{SCOPE}:")


def limit_label(plan: str | None) -> str:
    """*plan* as a person reads it ("Claude Code"), "" when it is not known."""
    if not plan:
        return ""
    if plan == _KIRO_PLAN:
        return "Kiro"
    from kiro_crew.crewmate_harness import display_stored_harness, harness_label

    return harness_label(plan) if display_stored_harness(plan) == plan else ""


def request_usage_refresh() -> None:
    """Ask for a fresh GetUsageLimits reading: a Kiro 402 was just met.

    The dashboard's next usage poll takes the request (:func:`take_refresh_request`)
    and refreshes, so the bars show the spent window and its reset, and the reading
    that lands holds background passes until that reset (:func:`note_usage_windows`).
    """
    global _refresh_requested, _limit_met_at
    with _lock:
        _refresh_requested = True
        _limit_met_at = time.monotonic()


def take_refresh_request() -> bool:
    """Whether a refresh was asked for since the last call; clears the request."""
    global _refresh_requested
    with _lock:
        asked, _refresh_requested = _refresh_requested, False
    return asked


def note_usage_windows(windows: Sequence[UsageWindowReading]) -> None:
    """Keep the newest reading's windows; after a Kiro 402, hold until its spent window resets.

    A spent window alone stops nothing (bonus or pack credits may still pay), so the
    hold starts only when a Kiro 402 was met in the last :data:`_LIMIT_MET_SECS`. An
    empty *windows* is a reading without windows.
    """
    global _windows, _limit_met_at, _spent_until
    reset_at = spent_reset_at(list(windows))
    with _lock:
        _windows = tuple(windows)
        if windows:
            _spent_until = reset_at or 0.0
        met = _limit_met_at is not None and time.monotonic() - _limit_met_at <= _LIMIT_MET_SECS
        # The same bound :func:`limit_reset_at` holds a wait to, so a far reset
        # (a spent monthly window) stops work as before and holds nothing.
        near = reset_at is not None and reset_at - time.time() <= MAX_RESET_AHEAD_SECS
        if met and near:
            _limit_met_at = None
        else:
            reset_at = None
    if reset_at is not None:
        note_hold(reset_at, _KIRO_PLAN)  # the reading is the Kiro account's


def note_published_windows(published: object) -> None:
    """:func:`note_usage_windows` for a published reading's ``windows`` (``{name, percent, resets_at?}``)."""
    rows = published if isinstance(published, list) else []
    readings = [
        UsageWindowReading(
            str(w.get("name", "")),
            float(w["percent"]),
            float(w["resets_at"]) if isinstance(w.get("resets_at"), (int, float)) else None,
        )
        for w in rows
        if isinstance(w, dict) and isinstance(w.get("percent"), (int, float))
    ]
    note_usage_windows(readings)


def forget_account() -> None:
    """The Kiro account changed: drop its windows, its hold and any 402 not yet read."""
    global _hold_account, _spent_until
    _drop_account_state()
    with _lock:
        _hold_account = _LEFT
        _spent_until = None


def _drop_account_state() -> None:
    global _windows, _limit_met_at, _account
    with _lock:
        _account = None
        _windows = ()
        # A hold that names no harness may be this account's; another plan's is not.
        for plan in (_KIRO_PLAN, None):
            _hold_until.pop(plan, None)
        _limit_met_at = None


def _account_tag(account: tuple[str | None, ...]) -> str:
    """Short digests of what names *account*, to save beside a hold: the store names no account.

    One digest for a sign-in to Crew; for kiro-cli's sign-in, one each for the source, the
    user id and the e-mail, empty for what a reading lacks (:func:`_same_account`). A new
    sign-in to Crew, or an API key read by a new gateway process, has a new identity and so
    a new tag: its held job runs once more, meets the limit and is held again.
    """
    vault_fp, *names = account
    parts: list[str | None] = [vault_fp] if vault_fp else ["kiro-cli", *names]
    return ".".join(_digest(part) if part else "" for part in parts)


def _digest(name: str) -> str:
    # A key derivation, not a bare hash: the salt is fixed so a restart gets the same tag,
    # and the rounds are what makes guessing an account from the store expensive.
    raw = hashlib.pbkdf2_hmac("sha256", name.encode("utf-8", "replace"), _TAG_SALT, _TAG_ROUNDS)
    return raw.hex()[:16]


def _same_account(one: str, other: str) -> bool:
    """Whether two tags can be one account: nothing both of them name differs."""
    return all(not a or not b or a == b for a, b in zip(one.split("."), other.split(".")))


def hold_account() -> str:
    """The tag of the account the newest reading named, "" when it named none.

    Saved beside a new hold, so the last account named before it is no answer. The tag
    keeps what earlier readings of the same account named and the newest one lacks.
    """
    with _lock:
        return "" if _account is None else _hold_account


def usage_hold_ends(account: str, until: float) -> float:
    """When a hold until *until*, read off the usage of *account* (its tag), ends; 0.0 at once.

    At once when the readings are for another account. Else no later than the windows the
    newest reading with windows still shows spent, so at once when it shows none. Judged on
    every read of the schedule and never written, so no save or late merge can lose or undo
    the end of a hold. Before this process has a reading, or for a hold that names no
    account, nothing disproves the account.
    """
    with _lock:
        current, spent_until = _hold_account, _spent_until
    if not _same_account(account, current):
        return 0.0
    return until if spent_until is None else min(until, spent_until)


def note_account(account: tuple[str | None, str | None], email: object = None) -> None:
    """Usage was read for *account*: when the state here is another account's, drop it.

    Kept here, not taken from the last reading served: a failure marker that names
    no account can come between the two accounts, and must not hide the change.
    *account* is the Crew sign-in's fingerprint and kiro-cli's user id; *email* names a
    kiro-cli sign-in that has no user id, such as a Builder ID. With none of them the
    account is unknown: it proves no change to the holds scheduled jobs saved
    (:func:`usage_hold_ends`).
    """
    global _account, _hold_account, _spent_until
    named = (*account, email if isinstance(email, str) and not account[0] else None)
    known = named if any(named) else None
    tag = "" if known is None else _account_tag(known)
    with _lock:
        # A reading of the same account can lack the e-mail, so only another one is a change.
        changed = _account is not None and (
            named[:2] != _account[:2] or bool(named[2] and _account[2] and named[2] != _account[2])
        )
    if changed:
        _drop_account_state()
    with _lock:
        _account = known
        if not _same_account(tag, _hold_account):
            _hold_account = tag
            _spent_until = None
        elif tag:  # the same account: keep what an earlier reading named and this one lacks
            earlier = _hold_account.split(".")
            earlier += [""] * (tag.count(".") + 1 - len(earlier))
            _hold_account = ".".join(a or b for a, b in zip(tag.split("."), earlier))


def reset_from_usage(exc: BaseException) -> bool:
    """Whether *exc*'s reset is read off the account's usage: a Kiro limit that names none."""
    return (
        getattr(exc, "usage_limit_reset_at", None) is None
        and getattr(exc, "kiro_usage_limit", False) is True
    )


def _known_reset(exc: BaseException) -> object:
    if not reset_from_usage(exc):
        return getattr(exc, "usage_limit_reset_at", None)
    with _lock:
        windows = list(_windows)
    return spent_reset_at(windows)


def limit_reset_at(exc: BaseException, now: float | None = None) -> float | None:
    """Epoch seconds the spent limit on *exc* opens again, when it is known; else ``None``.

    ``None`` unless *exc* is tagged ``usage_limit`` and its reset (its own clause,
    else for a Kiro limit the newest reading's spent windows) is ahead of *now* and
    within :data:`MAX_RESET_AHEAD_SECS`. Never raises.
    """
    if getattr(exc, "usage_limit", False) is not True:
        return None
    at = _known_reset(exc)
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at):
        return None
    current = time.time() if now is None else now
    if not 0 < at - current <= MAX_RESET_AHEAD_SECS:
        return None
    return float(at)


def set_usage_refresher(refresher: Callable[[], Awaitable[object]] | None) -> None:
    """Register how this process reads usage now (the dashboard's usage refresh), or clear it."""
    global _refresher
    _refresher = refresher


async def resolve_reset(exc: BaseException, timeout: float = _RESOLVE_SECS) -> None:
    """Read usage once, now, for a Kiro 402 whose reset is not known yet.

    The 402 names no reset, so before a caller decides between waiting and failing
    (a cron run, a sub-agent, a TaskRunner step, a workflow agent call, a
    consolidation pass) the reading that names the spent window is fetched here,
    bounded by *timeout*; the reading notes its windows (:func:`note_usage_windows`)
    and :func:`limit_reset_at` then answers. Parallel runs meet one limit together,
    so a caller joins the read another one started. No refresher (no dashboard in this
    process), any other error, or a reset already known returns at once. A slow refresh
    goes on after *timeout* and the caller keeps today's stop. Never raises.
    """
    if getattr(exc, "kiro_usage_limit", False) is not True or limit_reset_at(exc) is not None:
        return
    refresher = _refresher
    if refresher is None:
        return
    try:
        task = next((t for t in _refreshing if not t.done()), None)
        if task is None:
            task = asyncio.ensure_future(refresher())
            _refreshing.add(task)
            task.add_done_callback(_refreshing.discard)
        await asyncio.wait_for(asyncio.shield(task), timeout)
    except Exception:  # noqa: BLE001 - a failed read keeps today's stop
        logger.debug("Usage read after a usage limit failed", exc_info=True)


def limit_plan_of(exc: BaseException) -> str | None:
    """The plan the spent limit on *exc* is on, ``None`` when the error names no harness."""
    return limit_plan(getattr(exc, "usage_limit_backend", None))


def note_hold(reset_at: float, plan: str | None = None) -> None:
    """Hold background passes on *plan* until *reset_at*; a later reset extends its hold.

    With no *plan* the limit's harness is not known, and the hold counts for every plan.
    """
    with _lock:
        _hold_until[plan] = max(float(reset_at), _hold_until.get(plan, 0.0))


def hold_until(now: float | None = None, *, backend: str | None = None) -> float | None:
    """The reset background passes on *backend* wait for, or ``None`` when none is in force.

    Its own plan's hold or one that names no harness, the later of the two. With no
    *backend* the caller cannot tell where it would run, so it waits for every hold.
    """
    plan = limit_plan(backend)
    with _lock:
        ends = [at for held, at in _hold_until.items() if plan is None or held in (plan, None)]
    current = time.time() if now is None else now
    at = max(ends, default=0.0)
    return at if at > current else None


def hold_in_force(now: float | None = None, *, backend: str | None = None) -> bool:
    """Whether background passes on *backend* send nothing now (:func:`hold_until` is set)."""
    return hold_until(now, backend=backend) is not None


async def record_hold(exc: BaseException) -> None:
    """Hold background passes until *exc*'s reset, read first when a Kiro 402 names none."""
    await resolve_reset(exc)
    reset_at = limit_reset_at(exc)
    if reset_at is not None:
        note_hold(reset_at, limit_plan_of(exc))


def refuse_while_held(error: type[Exception], *, backend: str | None = None) -> None:
    """Raise *error* while background passes on *backend* hold for a spent limit's reset."""
    if hold_in_force(backend=backend):
        raise error("usage limit spent until its reset")


def first_notice(reset_at: float, plan: str | None = None) -> bool:
    """True once per window of *plan*: the first caller for a reset rings the bell, no later one."""
    with _lock:
        noticed = _noticed_reset.get(plan)
        if noticed is not None and abs(reset_at - noticed) <= _SAME_WINDOW_SECS:
            return False
        _noticed_reset[plan] = float(reset_at)
        return True


def reset_state() -> None:
    """Forget the holds, the notices, the windows, any refresh request and the refresher. Test helper."""
    global _windows, _refresh_requested, _limit_met_at, _refresher
    global _account, _hold_account, _spent_until
    _refresher = None
    _refreshing.clear()
    with _lock:
        _account = None
        _hold_account = ""
        _spent_until = None
        _hold_until.clear()
        _noticed_reset.clear()
        _windows = ()
        _refresh_requested = False
        _limit_met_at = None


__all__ = [
    "CHAT_RESOLVE_SECS",
    "SCOPE",
    "first_notice",
    "forget_account",
    "hold_account",
    "hold_in_force",
    "hold_until",
    "is_limit_scope",
    "limit_label",
    "limit_plan",
    "limit_plan_of",
    "limit_reset_at",
    "limit_scope",
    "note_account",
    "note_hold",
    "note_published_windows",
    "note_usage_windows",
    "record_hold",
    "refuse_while_held",
    "request_usage_refresh",
    "reset_from_usage",
    "reset_state",
    "resolve_reset",
    "set_usage_refresher",
    "take_refresh_request",
    "usage_hold_ends",
]
