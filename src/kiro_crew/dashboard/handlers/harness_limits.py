"""``GET /api/spawn/harness-limits`` -- how full each installed harness's plan is, for an agent.

``resource_status`` prints it, so an agent can look before it hands out work or picks a
harness. A harness whose adapter can be asked is asked through a process that already
runs (:mod:`kiro_crew.agent_sdk.harness_limits`); Kiro's numbers are the usage reading the
dashboard keeps. Every other answer is ``unknown`` with a reason.

Only the owner's own agents are answered: an internal caller with an attested session,
that is no Bot with a memory of its own and no app's session. A browser and another
machine are refused, and so is a chat a Slack shared user drives
(``dashboard/shared_turn.py``, which refuses every ``/api/spawn/<name>`` it does not list).

Readings live in this process's memory, one per harness.
shortcut: one line per harness, about the sign-in of its newest process; key the readings by
sign-in once a harness can have several.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Mapping
from typing import Any

from aiohttp import web

from kiro_crew.agent_sdk import backend_install
from kiro_crew.agent_sdk.backends import ACP_BACKEND_KAS
from kiro_crew.agent_sdk.harness_limits import (
    ASK_TIMEOUT_SECS,
    MAX_READING_AGE_SECS,
    NO_LIMIT_DATA,
    NOT_RUNNING,
    NOT_SAID,
    READ_FAILED,
    SIGN_IN_CHANGED,
    SIGNED_OUT,
    LimitReading,
    LimitWindow,
    ask_limits,
    limits_now,
    reset_time,
    unknown,
)
from kiro_crew.dashboard import usage_limit_refresh
from kiro_crew.dashboard.handlers._shared import (
    member_request_scope,
    private_owner_surface_refusal,
)
from kiro_crew.dashboard.handlers.kiro_usage_fields import has_reading
from kiro_crew.dashboard.handlers.sessions import _REASON_SIGNIN_REQUIRED
from kiro_crew.loop_lock import LoopBoundLock

logger = logging.getLogger(__name__)

#: A harness is asked again only after this long, whoever asks and whatever it said. What
#: it said is told for just as long: after that, nobody has confirmed it.
_ASK_AGAIN_SECS = 60.0

#: One caller asks; the others wait for the same answer.
_lock = LoopBoundLock()
_asked_at: dict[str, float] = {}
_kept: dict[str, LimitReading | str] = {}
#: Wall time, like every reset. A module binding so a test can drive it.
_clock = time.time


def _may_ask(backend: str) -> bool:
    """Whether *backend* is due to be asked again; the caller asks it when so."""
    now = _clock()
    if 0 <= now - _asked_at.get(backend, float("-inf")) < _ASK_AGAIN_SECS:
        return False
    _asked_at[backend] = now
    return True


async def _asked_limits(state: Any, backend: str) -> dict[str, object]:
    if _may_ask(backend):
        _kept[backend] = READ_FAILED  # until it answers: an earlier answer does not stand
        _kept[backend] = await ask_limits(backend, state.sessions)
        if _kept[backend] in (NOT_RUNNING, SIGN_IN_CHANGED):
            del _asked_at[backend]  # not asked, so one that starts now is asked at once
    kept = _kept[backend]
    return unknown(kept) if isinstance(kept, str) else limits_now(kept, _clock())


def _kiro_reading(usage: Mapping[str, Any], read_at: float) -> LimitReading | str:
    """The dashboard's usage reading as a :class:`LimitReading`, or why it says nothing."""
    if usage.get("reason") == _REASON_SIGNIN_REQUIRED:
        return SIGNED_OUT
    if usage.get("stale") or not has_reading(usage):
        return NO_LIMIT_DATA if usage.get("reason") else READ_FAILED
    pool = usage.get("credit_pool") or {}
    if pool.get("used", 0) >= pool.get("total", math.inf):
        return NOT_SAID  # an organization's used-up pool can stop a member with a share left
    windows = tuple(
        LimitWindow(w["name"], w["percent"], w["resets_at"], w["percent"] >= 100)
        for w in usage.get("windows", ())
        if w.get("resets_at")  # one that is not running reads 0% whatever was used
    )
    if windows:
        spent = any(w.full for w in windows)
        return LimitReading(windows, read_at, spent, bool(usage.get("extra_credits")))
    used = usage.get("percentage")
    if used is None or not usage.get("credits_plan"):  # a plan of 0 credits is kept as 0% used
        return NO_LIMIT_DATA
    if used == 100:  # past it, work has gone on; at it, only the next request tells
        return NOT_SAID
    # ``resets`` is a date; the monthly plan renews at its first minute in UTC.
    reset = reset_time(f"{usage.get('resets')}T00:00:00Z", read_at)
    return LimitReading((LimitWindow("1 month", used, reset, used > 100),), read_at)


async def _kiro_limits(state: Any) -> dict[str, object]:
    """Kiro's limits, read under the dashboard's own rules for whose reading it is.

    A reading too old to tell starts the dashboard's refresh, behind its sign-in checks:
    the top bar starts it only while a dashboard is open.
    """
    # Call-time import: the session handlers import the chat package.
    from kiro_crew.dashboard.handlers import sessions

    old = _clock() - sessions._usage_cache_ts > MAX_READING_AGE_SECS
    if old and _may_ask(ACP_BACKEND_KAS):
        refresh = asyncio.create_task(usage_limit_refresh._read(state))
        state._background_tasks.add(refresh)
        refresh.add_done_callback(state._background_tasks.discard)
        await asyncio.wait({refresh}, timeout=ASK_TIMEOUT_SECS)
    read_at = sessions._usage_cache_ts
    said = _kiro_reading(await sessions.cached_usage_for_current_signin(), read_at)
    return unknown(said) if isinstance(said, str) else limits_now(said, _clock())


async def installed_limits(state: Any) -> list[dict[str, object]]:
    """One row per installed harness, under the name ``spawn_run`` takes as ``backend``."""
    probed = await asyncio.to_thread(backend_install.probe_backends)
    installed = [s for s in probed if s.installed == backend_install.INSTALLED]
    async with _lock:
        told = await asyncio.gather(
            *(
                (
                    _kiro_limits(state)
                    if s.backend == ACP_BACKEND_KAS
                    else _asked_limits(state, s.backend)
                )
                for s in installed
            ),
            return_exceptions=True,
        )
    rows: list[dict[str, object]] = []
    for harness, limits in zip(installed, told):
        if isinstance(limits, BaseException):
            logger.warning(
                "harness limits of %s could not be read", harness.policy_id, exc_info=limits
            )
            limits = unknown(READ_FAILED)
        name = "kiro" if harness.backend == ACP_BACKEND_KAS else harness.policy_id
        rows.append({"harness": name, **limits})
    return rows


async def api_spawn_harness_limits(request: web.Request) -> web.Response:
    """GET /api/spawn/harness-limits -- each installed harness's limits, for the owner's agents."""
    if request.get("internal_auth") is not True or request.get("app"):
        return web.json_response(
            {"error": "This route answers the owner's own agents only.", "code": "agent_route"},
            status=403,
        )
    refusal = await private_owner_surface_refusal(request, "harness_limits.read")
    if refusal is not None:
        return refusal
    scope = await member_request_scope(request)
    if not scope.verified or not scope.session:
        return web.json_response(
            {"error": "The calling session could not be verified.", "code": "caller_unverified"},
            status=409,
        )
    return web.json_response({"harnesses": await installed_limits(request.app["state"])})
