"""How full a harness's plan is, as the harness itself reports it.

An ACP adapter that announces ``agentCapabilities.quota`` answers the draft
``quota/status`` with pools of usage windows. :func:`ask_limits` asks a process that
already runs, off every session's queue, so the question takes no frame of a running
turn and calls no model. :func:`limits_now` says what a reading means at one moment:
``used_up``, ``over_plan``, ``room`` or ``unknown``.

An answer that does not say enough is ``unknown`` with a reason in this module's own
words, never a guess. A reading keeps each window's length, share used and reset, and
nothing else of the answer: no amount, plan, account or vendor text.
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Final

from kiro_crew import platform_compat
from kiro_crew.acp.session_handle_runtime_contract import AcpRequestTimeout, AcpRuntimeError
from kiro_crew.agent_sdk.backends import ACP_BACKEND_CODEX
from kiro_crew.agent_sdk.background_tasks import _session_client
from kiro_crew.agent_sdk.codex_transcripts import codex_home
from kiro_crew.monitoring.limits import describe_duration
from kiro_crew.usage_limit_contract import USAGE_RESET_MAX_AHEAD_SECS, reset_at_from_wire

#: A reading older than this is not told.
MAX_READING_AGE_SECS: Final = 600.0
#: How long one question waits. Under the write's own 5 s bound even with the extra
#: second :func:`ask_limits` allows, because that bound declares the process dead.
ASK_TIMEOUT_SECS: Final = 3.0

NOT_RUNNING: Final = "it is not running, so it could not be asked"
NOT_REPORTED: Final = "Kiro Crew cannot read its plan limits yet"
NO_ANSWER: Final = "it did not answer in time"
READ_FAILED: Final = "its limits could not be read"
SIGNED_OUT: Final = "it is signed out"
SIGN_IN_CHANGED: Final = "its sign-in may have changed since its newest process started"
NO_LIMIT_DATA: Final = "it sent no limit data, which does not prove that there is no limit"
NOT_SAID: Final = "it does not say whether work can go on"
TOO_OLD: Final = "the last reading is too old"
RESET_PASSED: Final = "a limit has reset since the last reading"

#: The pool every model of a harness draws on, and the paid one that takes over after it.
#: shortcut: Claude's adapter answers from 0.117.1 on (``plan``, ``extra_usage``) but runs
#: one process per chat, which cannot be asked beside a turn; add it here once it can.
_POOLS: Final = {ACP_BACKEND_CODEX: ("codex", "credits")}
#: ACP's "Authentication required".
_AUTH_REQUIRED: Final = -32000
_WINDOW_LENGTH: Final = re.compile(r"P(?:(\d{1,5})D)?(?:T(?:(\d{1,5})H)?(?:(\d{1,5})M)?)?")


@dataclass(frozen=True)
class LimitWindow:
    """One usage window: *used* percent of it, until *resets_at* (epoch seconds).

    A *full* one stops nothing by itself: only :attr:`LimitReading.exhausted` says so.
    """

    name: str
    used: float | None
    resets_at: float | None
    full: bool


@dataclass(frozen=True)
class LimitReading:
    """What one answer said. *exhausted* and *paid_extra* are the pools' own states."""

    windows: tuple[LimitWindow, ...]
    read_at: float
    exhausted: bool = False
    paid_extra: bool = False


async def ask_limits(backend: str, sessions: Any) -> LimitReading | str:
    """*backend*'s limits from its newest running process, or why they are unknown.

    The newest, because an older one can still hold the sign-in it started with. So can the
    newest, once somebody has signed in after its start: then it is not asked. None is
    started: the caller may be asking because memory is short.
    """
    if backend not in _POOLS:
        return NOT_REPORTED
    held = [*sessions.active_providers(), *sessions.warm_providers()]
    runtimes = [getattr(_session_client(provider), "_runtime", None) for provider in held]
    runtimes.append(sessions.peek_background_runtime())
    running = [r for r in runtimes if r is not None and r.acp_backend == backend and r.is_alive()]
    if not running:
        return NOT_RUNNING
    able = [r for r in running if isinstance(r._agent_capabilities.get("quota"), Mapping)]
    if not able:
        return NOT_REPORTED
    newest = max(able, key=lambda runtime: runtime.spawn_monotonic or 0.0)
    if await asyncio.to_thread(_codex_signed_in_since, newest):
        return SIGN_IN_CHANGED
    question = newest.extension_request("quota/status", {}, timeout=ASK_TIMEOUT_SECS)
    try:
        answer = await asyncio.wait_for(question, ASK_TIMEOUT_SECS + 1)
    except (AcpRequestTimeout, asyncio.TimeoutError):
        return NO_ANSWER
    except AcpRuntimeError as exc:
        error = exc.rpc_error
        signed_out = isinstance(error, dict) and error.get("code") == _AUTH_REQUIRED
        return SIGNED_OUT if signed_out else READ_FAILED
    return reading_from_quota(answer, backend, time.time())


def _codex_signed_in_since(runtime: Any) -> bool:
    """Whether Codex's sign-in file, or a link on the way to it, is newer than *runtime*'s process.

    Only their times are compared; the file is never opened. A link counts because it is new
    when somebody points it at another saved sign-in, which is old.

    shortcut: a renewed token writes the file too, which costs an ``unknown`` until the next
    process. A change is not seen with no file (a sign-in in the system's keyring, or a
    sign-out), where another old folder takes the place of Codex's own, and maybe on Windows
    where a saved file is copied or moved in; compare the accounts once an adapter names the
    one its process holds.
    """
    home = codex_home(runtime._extra_env)
    if home is None:
        return False
    path = home / "auth.json"
    try:
        seen = [path.stat()]
    except FileNotFoundError:
        return False
    # Each link in the kernel's own order, from the root on, and 40 at most. Walked here because
    # ``platform_compat.traversed_components_and_links`` is for POSIX paths only.
    for _ in range(40):
        parts = (*reversed(path.parents), path)
        link = next(filter(platform_compat.is_link_or_junction, parts), None)
        if link is None:
            break
        seen.append(link.lstat())
        path = link.parent / link.readlink() / path.relative_to(link)
    # ``st_ctime`` too: a saved sign-in that is moved into place keeps its ``st_mtime``.
    return any(max(one.st_mtime, one.st_ctime) > runtime._spawn_wall for one in seen)


def reading_from_quota(answer: object, backend: str, read_at: float) -> LimitReading | str:
    """A ``quota/status`` *answer* as a reading, or why it says nothing."""
    main_id, paid_id = _POOLS[backend]
    pools = {pool.get("poolId"): pool for pool in _entries(answer, "pools")}
    main = pools.get(main_id, {})
    exhausted = main.get("state") == "exhausted"
    windows = []
    for meter in _entries(main, "meters"):
        used = _share(meter.get("usedPercent"))
        full = meter.get("status") == "exceeded" or (used or 0) >= 100
        if full or used is not None:
            name, reset = _window_name(meter.get("window")), meter.get("resetsAt")
            windows.append(LimitWindow(name, used, reset_time(reset, read_at), full))
    if not windows and not exhausted:
        return NO_LIMIT_DATA
    if main.get("state") not in ("available", "exhausted"):
        return NOT_SAID
    paid_extra = pools.get(paid_id, {}).get("state") == "available"
    return LimitReading(tuple(windows), read_at, exhausted, paid_extra)


def limits_now(reading: LimitReading, now: float) -> dict[str, object]:
    """What an agent is told of *reading* at *now* (epoch seconds)."""
    if not 0 <= now - reading.read_at <= MAX_READING_AGE_SECS:
        return unknown(TOO_OLD)
    live = [w for w in reading.windows if w.resets_at is None or w.resets_at > now]
    full = [w for w in live if w.full]
    if not full and (any(w.full for w in reading.windows) or not (live or reading.exhausted)):
        return unknown(RESET_PASSED)
    until = [w.resets_at for w in full if w.resets_at is not None]
    told: dict[str, object] = {"state": "over_plan" if reading.exhausted or full else "room"}
    if reading.exhausted and not reading.paid_extra:
        told["state"] = "used_up"
        if until and len(until) == len(full):
            told["until"] = _utc(max(until))
    return {
        **told,
        "windows": [
            {
                "window": w.name,
                # Rounded down, so a plan with anything left never reads 100.
                "used": None if w.used is None else math.floor(w.used),
                "resets": None if w.resets_at is None else _utc(w.resets_at),
            }
            for w in live
        ],
        "read_at": _utc(reading.read_at),
        "age_seconds": round(now - reading.read_at),
    }


def unknown(why: str) -> dict[str, object]:
    """The ``unknown`` answer: carry on as before. *why* is one of this module's reasons."""
    return {"state": "unknown", "why": why}


def _entries(holder: object, key: str) -> list[Mapping[str, Any]]:
    found = holder.get(key) if isinstance(holder, Mapping) else None
    return [e for e in found if isinstance(e, Mapping)] if isinstance(found, list) else []


def _share(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def reset_time(value: object, read_at: float) -> float | None:
    """Epoch seconds of a reset, a passed one too: :func:`limits_now` judges it later.

    ``None`` for one further after *read_at* than any window is long.
    """
    return reset_at_from_wire(value, 0.0, max_ahead=read_at + USAGE_RESET_MAX_AHEAD_SECS)


def _utc(at: float) -> str:
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _window_name(length: object) -> str:
    """``PT5H`` as "5 hours". The id is no name: a weekly window can sit in the first slot."""
    match = _WINDOW_LENGTH.fullmatch(length) if isinstance(length, str) else None
    days, hours, minutes = (int(n or 0) for n in match.groups()) if match else (0, 0, 0)
    secs = 60 * (minutes + 60 * (hours + 24 * days))
    return describe_duration(secs) if secs else "a window"
