"""How full each harness's plan is, as ``resource_status`` tells an agent.

The used-up answer has the fields Codex sent for a plan whose 5-hour limit was full, with
invented numbers in them.
What these pin: every state, each reason for ``unknown``, how long a reading is told, one
question a minute to the newest process, who may read the route, and that only windows,
shares and times leave it.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from conftest import requires_symlinks
from kiro_crew.acp.session_handle_runtime_contract import AcpRequestTimeout, AcpRuntimeError
from kiro_crew.agent_sdk import backend_install
from kiro_crew.agent_sdk.backends import (
    ACP_BACKEND_CLAUDE,
    ACP_BACKEND_CODEX,
    ACP_BACKEND_KAS,
    ACP_BACKEND_OPENCODE,
)
from kiro_crew.dashboard.handlers import sessions
from kiro_crew.dashboard.handlers._shared import MemberScope
from kiro_crew.dashboard.handlers._shared_member_scope import _MEMBER_SCOPE_KEY

# Skipped, not a collection error, on a tree without the change (prove.py's reverted run),
# so the red-without-it test in test_mcp_core_more_coverage.py still runs.
limits = pytest.importorskip("kiro_crew.agent_sdk.harness_limits")
route = pytest.importorskip("kiro_crew.dashboard.handlers.harness_limits")
tool = pytest.importorskip("kiro_crew.mcp_tools.spawn_parts.harness_limits")

ME = "dashboard:chat-mine"
NOW = datetime(2026, 12, 25, 23, tzinfo=timezone.utc).timestamp()
FIVE_HOUR_RESET = "2026-12-26T00:00:00Z"
WEEKLY_RESET = "2026-12-29T08:00:00Z"


def _answer(state: str = "exhausted", used: float = 100, credits: str = "exhausted") -> dict:
    """Codex's ``quota/status`` answer, field for field, with the given facts in it.

    ``codex-acp`` marks a window ``exceeded`` from 100% on, whatever its pool's state is.
    """
    return {
        "pools": [
            {
                "poolId": "codex",
                "state": state,
                "meters": [
                    {
                        "meterId": "primary",
                        "label": "5h limit",
                        "usedPercent": used,
                        "window": "PT5H",
                        "resetsAt": "2026-12-26T00:00:00.000Z",
                        **({"status": "exceeded"} if used >= 100 else {}),
                    },
                    {
                        "meterId": "secondary",
                        "label": "Weekly limit",
                        "usedPercent": 58,
                        "window": "P7D",
                        "resetsAt": "2026-12-29T08:00:00.000Z",
                    },
                ],
            },
            {
                "poolId": "credits",
                "label": "Credits",
                "state": credits,
                "meters": [{"meterId": "balance", "status": "exceeded"}],
            },
        ]
    }


def _told(answer: object, now: float = NOW) -> dict:
    reading = limits.reading_from_quota(answer, ACP_BACKEND_CODEX, NOW)
    return limits.unknown(reading) if isinstance(reading, str) else limits.limits_now(reading, now)


# ── what one answer means ───────────────────────────────────────────────────


def test_a_used_up_plan_says_until_when_and_nothing_of_the_account() -> None:
    told = _told(_answer())
    assert told == {
        "state": "used_up",
        "until": FIVE_HOUR_RESET,
        "windows": [
            {"window": "5 hours", "used": 100, "resets": FIVE_HOUR_RESET},
            {"window": "7 days", "used": 58, "resets": WEEKLY_RESET},
        ],
        "read_at": "2026-12-25T23:00:00Z",
        "age_seconds": 0,
    }


def test_two_full_windows_block_until_the_later_reset() -> None:
    answer = _answer()
    five_hours, weekly = answer["pools"][0]["meters"]
    weekly["status"] = "exceeded"
    assert _told(answer)["until"] == WEEKLY_RESET
    # The first one resets while the reading is told: the other still holds.
    five_hours["resetsAt"] = "2026-12-25T23:05:00Z"
    told = _told(answer, NOW + 301)
    assert (told["until"], [w["window"] for w in told["windows"]]) == (WEEKLY_RESET, ["7 days"])


@pytest.mark.parametrize(
    "resets",
    [
        None,
        # Further ahead than any window is long.
        "9999-12-31T23:59:59Z",
        "2027-01-30T00:00:00Z",
    ],
)
def test_a_used_up_plan_with_no_sensible_reset_has_no_time(resets: str | None) -> None:
    answer = _answer()
    five_hours, weekly = answer["pools"][0]["meters"]
    five_hours["resetsAt"] = resets
    weekly["status"] = "exceeded"  # when this one resets, the other may still be full
    told = _told(answer)
    assert (told["state"], "until" in told) == ("used_up", False)
    assert told["windows"][0] == {"window": "5 hours", "used": 100, "resets": None}


@pytest.mark.parametrize(
    "answer, state",
    [
        (_answer("available", 42.9), "room"),
        (_answer(credits="available"), "over_plan"),
    ],
)
def test_a_plan_work_can_go_on_with(answer: dict, state: str) -> None:
    told = _told(answer)
    assert (told["state"], "until" in told) == (state, False)


@pytest.mark.parametrize("used", [100, 104])
@pytest.mark.parametrize("marked", [True, False])
def test_a_full_window_is_over_plan_while_codex_lets_work_go_on(used: int, marked: bool) -> None:
    answer = _answer("available", used)
    if not marked:
        del answer["pools"][0]["meters"][0]["status"]
    told = _told(answer)
    assert (told["state"], "until" in told) == ("over_plan", False)


def test_one_models_own_full_limit_leaves_room_for_the_others() -> None:
    """The heading says that such a limit is not shown (:func:`test_each_state_is_one_plain_line`)."""
    answer, own = _answer("available", 42), _answer()["pools"][0]
    answer["pools"].append({**own, "poolId": "one_model"})
    told = _told(answer)
    assert (told["state"], [w["used"] for w in told["windows"]]) == ("room", [42, 58])


def test_a_share_is_rounded_down_so_a_plan_with_anything_left_never_reads_full() -> None:
    assert _told(_answer("available", 99.9))["windows"][0]["used"] == 99


def test_a_full_pool_with_no_full_window_is_used_up_with_no_time() -> None:
    answer = _answer()
    answer["pools"][0]["meters"] = []
    told = _told(answer)
    assert (told["state"], "until" in told, told["windows"]) == ("used_up", False, [])


@pytest.mark.parametrize(
    "answer, why",
    [
        ({"pools": []}, limits.NO_LIMIT_DATA),
        (None, limits.NO_LIMIT_DATA),
        ({"pools": "none"}, limits.NO_LIMIT_DATA),
        # Only the paid pool, which is no plan limit.
        ({"pools": _answer()["pools"][1:]}, limits.NO_LIMIT_DATA),
        (
            {"pools": [{"poolId": "codex", "state": "available", "meters": [{}]}]},
            limits.NO_LIMIT_DATA,
        ),
        (_answer("something new", 40), limits.NOT_SAID),
        (_answer("something new", 100), limits.NOT_SAID),
    ],
)
def test_an_answer_that_does_not_say_enough_is_unknown(answer: object, why: str) -> None:
    assert _told(answer) == {"state": "unknown", "why": why}


@pytest.mark.parametrize(
    "length, name",
    [
        ("PT5H", "5 hours"),
        ("P1D", "1 day"),
        ("PT90M", "90 minutes"),
        ("P", "a window"),
        (5, "a window"),
    ],
)
def test_a_window_is_named_by_its_length(length: object, name: str) -> None:
    assert limits._window_name(length) == name


# ── how long a reading is told ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "answer, later, told",
    [
        (_answer("available", 40), 600, "room"),
        (_answer("available", 40), 601, limits.TOO_OLD),
        # Its reset is still ahead, but nobody has checked that it holds.
        (_answer(), 600, "used_up"),
        (_answer(), 601, limits.TOO_OLD),
        # The clock was set back.
        (_answer("available", 40), -1, limits.TOO_OLD),
    ],
)
def test_the_age_of_a_reading_decides_whether_it_is_told(
    answer: dict, later: int, told: str
) -> None:
    said = _told(answer, NOW + later)
    assert said.get("why", said["state"]) == told


@pytest.mark.parametrize("state", ["exhausted", "available"])
def test_once_a_full_window_has_reset_nothing_is_told(state: str) -> None:
    answer = _answer(state)
    answer["pools"][0]["meters"][0]["resetsAt"] = "2026-12-25T23:05:00Z"
    assert _told(answer, NOW + 299)["state"] in ("used_up", "over_plan")
    assert _told(answer, NOW + 300)["why"] == limits.RESET_PASSED


# ── asking a harness ────────────────────────────────────────────────────────


def _runtime(
    answer: object = None,
    *,
    alive: bool = True,
    quota: bool = True,
    started: float = 1.0,
    wall: float = 0.0,
    home: object = "/no-sign-in-here",
) -> SimpleNamespace:
    """A Codex process that started at *wall*, with its sign-in file in *home*."""
    said = {"side_effect" if isinstance(answer, BaseException) else "return_value": answer}
    return SimpleNamespace(
        acp_backend=ACP_BACKEND_CODEX,
        is_alive=lambda: alive,
        spawn_monotonic=started,
        _spawn_wall=wall,
        _extra_env={"CODEX_HOME": str(home)} if home else {},
        _agent_capabilities={"quota": {}} if quota else {},
        extension_request=AsyncMock(**said),
    )


def _sessions(*runtimes: Any) -> SimpleNamespace:
    chats = [SimpleNamespace(_client=SimpleNamespace(_runtime=runtime)) for runtime in runtimes]
    return SimpleNamespace(
        # A chat whose harness has not started yet has no client.
        active_providers=lambda: [SimpleNamespace(_client=None), *chats],
        warm_providers=lambda: [],
        peek_background_runtime=lambda: None,
    )


def _rpc_error(code: int) -> AcpRuntimeError:
    error = AcpRuntimeError("vendor text")
    error.rpc_error = {"code": code, "message": "vendor text"}
    return error


@pytest.mark.parametrize(
    "runtimes, why",
    [
        ([], limits.NOT_RUNNING),
        ([_runtime(_answer(), alive=False)], limits.NOT_RUNNING),
        ([_runtime(_answer(), quota=False)], limits.NOT_REPORTED),
        ([_runtime(AcpRequestTimeout("slow"))], limits.NO_ANSWER),
        ([_runtime(_rpc_error(-32000))], limits.SIGNED_OUT),
        ([_runtime(_rpc_error(-32603))], limits.READ_FAILED),
        ([_runtime({"pools": []})], limits.NO_LIMIT_DATA),
    ],
)
def test_a_harness_that_cannot_tell_says_why(runtimes: list, why: str) -> None:
    assert asyncio.run(limits.ask_limits(ACP_BACKEND_CODEX, _sessions(*runtimes))) == why


@pytest.mark.parametrize("newest_first", [True, False])
def test_the_newest_process_is_asked(newest_first: bool) -> None:
    """An older chat still runs on the first account, whose plan is used up."""
    old = _runtime(_answer(), started=10.0)
    new = _runtime(_answer("available", 42), started=20.0)
    # Neither its place in the list nor one that is still starting decides.
    order = [new, old] if newest_first else [old, new]
    starting = _runtime(quota=False, started=30.0)
    reading = asyncio.run(limits.ask_limits(ACP_BACKEND_CODEX, _sessions(*order, starting)))
    assert (reading.exhausted, reading.windows[0].used) == (False, 42)
    old.extension_request.assert_not_awaited()


@pytest.mark.parametrize("own_home", [True, False], ids=["the chat's home", "the gateway's home"])
def test_a_saved_sign_in_moved_into_place_is_a_new_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, own_home: bool
) -> None:
    """``mv`` keeps the time at which the file was written."""
    (tmp_path / "auth.json").touch()
    os.utime(tmp_path / "auth.json", (0, 0))
    monkeypatch.setenv("CODEX_HOME", "/no-sign-in-here" if own_home else str(tmp_path))
    runtime = _runtime(_answer(), wall=time.time() - 60, home=tmp_path if own_home else None)
    said = asyncio.run(limits.ask_limits(ACP_BACKEND_CODEX, _sessions(runtime)))
    assert said == limits.SIGN_IN_CHANGED
    runtime.extension_request.assert_not_awaited()


@requires_symlinks
@pytest.mark.parametrize(
    "link, target",
    [("home", "two"), ("one/auth.json", "second.json"), ("current", "second.json")],
    ids=["the Codex home", "the file", "a link behind the file"],
)
def test_a_link_pointed_at_a_saved_sign_in_is_a_new_one(
    tmp_path: Path, link: str, target: str
) -> None:
    """Some tools change the account this way, and the saved file keeps its old times."""

    def point(name: str, at: str) -> None:
        (tmp_path / name).unlink(missing_ok=True)
        (tmp_path / name).symlink_to(tmp_path / at)

    for folder, saved in (("one", "first.json"), ("two", "second.json")):
        (tmp_path / folder).mkdir()
        (tmp_path / saved).touch()
    point("current", "first.json")
    point("one/auth.json", "current")
    point("two/auth.json", "second.json")
    point("home", "one")
    runtime = _runtime(_answer(), wall=time.time(), home=tmp_path / "home")

    def asked() -> Any:
        return asyncio.run(limits.ask_limits(ACP_BACKEND_CODEX, _sessions(runtime)))

    assert asked().exhausted  # links older than the process change nothing
    while (tmp_path / link).lstat().st_mtime <= runtime._spawn_wall:
        point(link, target)  # again while the files' clock lags behind the process's
    assert asked() == limits.SIGN_IN_CHANGED


@pytest.mark.parametrize("home", [None, "not/absolute"], ids=["no file", "no home to look in"])
def test_with_no_sign_in_file_the_newest_process_is_asked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, home: str | None
) -> None:
    """The sign-in is in the system's keyring, where a change of account cannot be seen."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    runtime = _runtime(_answer(), home=home)
    assert asyncio.run(limits.ask_limits(ACP_BACKEND_CODEX, _sessions(runtime))).exhausted


async def _never_ends(*_a: object, **_k: object) -> None:
    await asyncio.Event().wait()


def test_a_write_that_never_ends_is_no_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(limits, "ASK_TIMEOUT_SECS", 0)  # one second more is allowed
    runtime = _runtime()
    runtime.extension_request = _never_ends
    asked = limits.ask_limits(ACP_BACKEND_CODEX, _sessions(runtime))
    assert asyncio.run(asyncio.wait_for(asked, 30)) == limits.NO_ANSWER


def test_a_harness_kiro_crew_cannot_ask_is_not_asked() -> None:
    assert (
        asyncio.run(limits.ask_limits(ACP_BACKEND_CLAUDE, SimpleNamespace())) == limits.NOT_REPORTED
    )


# ── the rows an agent reads ─────────────────────────────────────────────────


class _Clock:
    now = NOW

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    """A clock inside the answer's windows."""
    ticking = _Clock()
    monkeypatch.setattr(route, "_clock", ticking)
    monkeypatch.setattr(limits, "time", SimpleNamespace(time=ticking))
    return ticking


def _installed(monkeypatch: pytest.MonkeyPatch, *backends: str, missing: tuple = ()) -> None:
    rows = [
        SimpleNamespace(
            backend=b,
            policy_id=b,
            installed=backend_install.MISSING if b in missing else backend_install.INSTALLED,
        )
        for b in (*backends, *missing)
    ]
    monkeypatch.setattr(backend_install, "probe_backends", lambda: rows)


def _rows(manager: Any) -> dict[str, dict]:
    state = SimpleNamespace(sessions=manager, _background_tasks=set())
    rows = asyncio.run(asyncio.wait_for(route.installed_limits(state), 30))
    return {row.pop("harness"): row for row in rows}


def test_two_chats_on_one_sign_in_are_one_question_a_minute(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX, ACP_BACKEND_OPENCODE, missing=(ACP_BACKEND_CLAUDE,))
    first, second = _runtime(_answer(), started=2.0), _runtime(_answer())
    rows = _rows(_sessions(first, second))
    # An adapter that is not installed has no row; one that cannot tell has.
    assert {name: row["state"] for name, row in rows.items()} == {
        "codex": "used_up",
        "opencode": "unknown",
    }
    clock.now += 59
    assert _rows(_sessions(first, second))["codex"]["age_seconds"] == 59
    assert (first.extension_request.await_count, second.extension_request.await_count) == (1, 0)
    clock.now += 1
    assert _rows(_sessions(first, second))["codex"]["age_seconds"] == 0
    assert first.extension_request.await_count == 2


def test_a_harness_that_starts_after_a_look_is_asked_at_once(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    assert _rows(_sessions())["codex"]["why"] == limits.NOT_RUNNING
    clock.now += 5
    assert _rows(_sessions(_runtime(_answer())))["codex"]["state"] == "used_up"


@pytest.mark.parametrize(
    "former, new",
    [(_answer(), _answer("available", 42)), (_answer("available", 42), _answer())],
    ids=["the former plan is full", "the new plan is full"],
)
def test_after_a_new_sign_in_only_a_process_started_since_is_told(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock, tmp_path: Path, former: dict, new: dict
) -> None:
    """A chat stays open on the former account while a run on the new one comes and goes."""
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    (tmp_path / "auth.json").touch()
    now = time.time()
    chat = _runtime(former, started=1.0, wall=now + 60, home=tmp_path)
    run = _runtime(new, started=2.0, wall=now + 180, home=tmp_path)

    def told(*runtimes: Any) -> str:
        row = _rows(_sessions(*runtimes))["codex"]
        return row.get("why", row["state"])

    assert told(chat) == _told(former)["state"]
    os.utime(tmp_path / "auth.json", (now + 120, now + 120))
    clock.now += 60
    assert told(chat) == limits.SIGN_IN_CHANGED
    assert told(chat, run) == _told(new)["state"]  # at once: nobody was asked a moment ago
    clock.now += 60
    assert told(chat) == limits.SIGN_IN_CHANGED
    assert chat.extension_request.await_count == 1


def test_a_sign_in_file_that_cannot_be_looked_at_is_not_a_missing_one(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    home = MagicMock()
    (home / "auth.json").stat.side_effect = PermissionError
    monkeypatch.setattr(limits, "codex_home", lambda _overrides: home)
    assert _rows(_sessions(_runtime(_answer())))["codex"]["why"] == limits.READ_FAILED


@requires_symlinks
@pytest.mark.parametrize(
    "target, told",
    [("missing.json", "used_up"), ("auth.json", limits.READ_FAILED)],
    ids=["a broken link", "a loop of links"],
)
def test_a_link_that_leads_nowhere_breaks_nothing(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock, tmp_path: Path, target: str, told: str
) -> None:
    """A broken link is answered as a missing file is."""
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    (tmp_path / "auth.json").symlink_to(tmp_path / target)
    row = _rows(_sessions(_runtime(_answer(), home=tmp_path)))["codex"]
    assert row.get("why", row["state"]) == told


def test_agents_that_ask_together_share_one_question(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    async def no_thread(call: Any, *args: Any) -> object:  # all five arrive at one open question
        return call(*args)

    async def answer_later(*_a: object, **_k: object) -> dict:
        await asyncio.sleep(0)
        return _answer()

    _installed(monkeypatch, ACP_BACKEND_CODEX)
    monkeypatch.setattr(asyncio, "to_thread", no_thread)
    runtime = _runtime()
    runtime.extension_request.side_effect = answer_later
    state = SimpleNamespace(sessions=_sessions(runtime), _background_tasks=set())

    async def wave() -> list:
        return await asyncio.gather(*(route.installed_limits(state) for _ in range(5)))

    assert {rows[0]["state"] for rows in asyncio.run(wave())} == {"used_up"}
    assert runtime.extension_request.await_count == 1


@pytest.mark.parametrize(
    "before, later_runtimes, told",
    [
        # Another account may be signed in by now, so its reset three days ahead proves nothing.
        (_answer(), [], limits.NOT_RUNNING),
        # A sub-agent's process ends with it, and it may have hit the limit after this.
        (_answer("available", 42), [], limits.NOT_RUNNING),
        (_answer(), [_runtime(AcpRequestTimeout("slow"))], limits.NO_ANSWER),
        (_answer(), [_runtime(RuntimeError("a fault"))], limits.READ_FAILED),
        (_answer(), [_runtime(_rpc_error(-32000))], limits.SIGNED_OUT),
        (_answer(), [_runtime(_answer("available", 1))], "room"),
    ],
    ids=[
        "used up, then its process ends",
        "room, then its process ends",
        "no answer in time",
        "a fault",
        "signed out",
        "room again",
    ],
)
def test_only_what_codex_confirmed_in_the_last_minute_is_told(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock, before: dict, later_runtimes: list, told: str
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    said_first = _rows(_sessions(_runtime(before)))["codex"]["state"]
    clock.now += 59
    assert _rows(_sessions(*later_runtimes))["codex"]["state"] == said_first
    for _look in range(2):
        clock.now += 1
        row = _rows(_sessions(*later_runtimes))["codex"]
        assert row.get("why", row["state"]) == told


def test_one_harness_that_breaks_does_not_hide_the_others(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX, ACP_BACKEND_KAS)
    monkeypatch.setattr(sessions, "cached_usage_for_current_signin", AsyncMock(side_effect=OSError))
    monkeypatch.setattr(sessions, "_usage_cache_ts", clock.now)
    rows = _rows(_sessions(_runtime(_answer())))
    assert rows["kiro"] == {"state": "unknown", "why": limits.READ_FAILED}
    assert rows["codex"]["state"] == "used_up"


# ── Kiro, from the reading the dashboard keeps ──────────────────────────────


def _kiro(monkeypatch: pytest.MonkeyPatch, clock: _Clock, usage: dict, age: int = 0) -> dict:
    _installed(monkeypatch, ACP_BACKEND_KAS)
    monkeypatch.setattr(sessions, "_vault_owns_usage", AsyncMock(return_value=False))
    monkeypatch.setattr(sessions, "_usage_cache", usage)
    monkeypatch.setattr(sessions, "_usage_cache_ts", clock.now - age)
    return _rows(_sessions())["kiro"]


def _month(percentage: float) -> dict:
    return {
        "plan": "KIRO POWER",
        "email": "someone@example.com",
        "credits_plan": 10000,
        "credits_used": percentage * 100,
        "percentage": percentage,
        "resets": "2027-01-01",
    }


def _windows(percent: float, **more: object) -> dict:
    hours = {"name": "5-hour limit", "percent": percent, "resets_at": int(NOW) + 3600}
    return {"plan": "KIRO POWER", "windows": [hours, {"name": "Weekly", "percent": 0}], **more}


@pytest.mark.parametrize(
    "usage, told",
    [
        (_month(41.2), "room"),
        (_month(130.5), "over_plan"),
        # At exactly 100% only the next request tells.
        (_month(100), limits.NOT_SAID),
        (_windows(100), "used_up"),
        (_windows(100, extra_credits=[{"kind": "bonus"}]), "over_plan"),
        (_windows(12), "room"),
        ({"available": False, "reason": "signin_required"}, limits.SIGNED_OUT),
        ({"available": False, "reason": "no_credit_pool"}, limits.NO_LIMIT_DATA),
        ({"credits_no_limit": True, "credits_used": 12.5}, limits.NO_LIMIT_DATA),
        # A plan of 0 credits, which the dashboard keeps as 0% used.
        ({**_month(0), "credits_plan": 0.0}, limits.NO_LIMIT_DATA),
        ({**_month(41.2), "stale": True}, limits.READ_FAILED),
        # No reading at all, which is also how another account's is served.
        ({"available": False}, limits.READ_FAILED),
    ],
)
def test_kiros_reading_is_told_in_the_same_words(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock, usage: dict, told: str
) -> None:
    row = _kiro(monkeypatch, clock, usage)
    assert row.get("why", row["state"]) == told
    assert not any(secret in json.dumps(row) for secret in ("POWER", "example.com", "10000"))


@pytest.mark.parametrize("own_share", [_month(40), _windows(40)], ids=["month", "windows"])
@pytest.mark.parametrize(
    "pool, told",
    [
        ({"used": 50000.0, "total": 50000.0}, limits.NOT_SAID),
        ({"used": 49999.0, "total": 50000.0}, "room"),
        # The service sent no limit for it.
        ({"used": 50000.0}, "room"),
    ],
)
def test_a_used_up_shared_pool_leaves_kiro_unknown(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock, own_share: dict, pool: dict, told: str
) -> None:
    row = _kiro(monkeypatch, clock, {**own_share, "credit_pool": pool})
    assert row.get("why", row["state"]) == told


def test_an_old_kiro_reading_starts_one_refresh_a_minute(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    async def refresh(_state: object) -> None:
        sessions._usage_cache, sessions._usage_cache_ts = _month(7), clock.now

    read = AsyncMock(side_effect=refresh)
    monkeypatch.setattr(route.usage_limit_refresh, "_read", read)
    assert _kiro(monkeypatch, clock, _month(41.2), age=599)["windows"][0]["used"] == 41
    read.assert_not_awaited()
    assert _kiro(monkeypatch, clock, _month(41.2), age=601)["windows"][0]["used"] == 7
    # The refresh ran a moment ago: it is not started again, and the old number is not told.
    assert _kiro(monkeypatch, clock, _month(41.2), age=601)["why"] == limits.TOO_OLD
    assert read.await_count == 1


def test_a_slow_kiro_refresh_holds_nobody_up(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    monkeypatch.setattr(route.usage_limit_refresh, "_read", _never_ends)
    monkeypatch.setattr(route, "ASK_TIMEOUT_SECS", 0)
    assert _kiro(monkeypatch, clock, _month(41.2), age=601)["why"] == limits.TOO_OLD


# ── who may read the route ──────────────────────────────────────────────────


def _request(scope: MemberScope, *, internal: bool = True, app_name: str = "") -> web.Request:
    app = web.Application()
    app["state"] = SimpleNamespace(sessions=_sessions(), _background_tasks=set())
    request = make_mocked_request(
        "GET", "/api/spawn/harness-limits", headers={"X-Session-Key": ME}, app=app
    )
    request["internal_auth"] = internal
    request["app"] = app_name
    request[_MEMBER_SCOPE_KEY] = scope
    return request


@pytest.mark.parametrize(
    "request_, status, code",
    [
        (_request(MemberScope(None, False, None), internal=False), 403, "agent_route"),
        (_request(MemberScope(ME, True, ""), app_name="notes"), 403, "agent_route"),
        (_request(MemberScope(ME, True, "a-bots-memory")), 403, "member_scope_denied"),
        (_request(MemberScope(ME, False, None)), 409, "member_identity_unavailable"),
        (_request(MemberScope(None, True, None)), 409, "caller_unverified"),
    ],
    ids=["browser", "app", "bot", "unproven", "no session"],
)
def test_only_the_owners_own_agents_are_answered(
    monkeypatch: pytest.MonkeyPatch, request_: web.Request, status: int, code: str
) -> None:
    read = AsyncMock()
    monkeypatch.setattr(route, "installed_limits", read)
    response = asyncio.run(route.api_spawn_harness_limits(request_))
    assert (response.status, json.loads(response.text)["code"]) == (status, code)
    read.assert_not_awaited()


def test_an_unproven_session_is_refused_by_the_last_check_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(route, "private_owner_surface_refusal", AsyncMock(return_value=None))
    response = asyncio.run(route.api_spawn_harness_limits(_request(MemberScope(ME, False, None))))
    assert (response.status, json.loads(response.text)["code"]) == (409, "caller_unverified")


def test_an_agent_reads_a_row_for_each_installed_harness(
    monkeypatch: pytest.MonkeyPatch, clock: _Clock
) -> None:
    _installed(monkeypatch, ACP_BACKEND_CODEX)
    response = asyncio.run(route.api_spawn_harness_limits(_request(MemberScope(ME, True, ""))))
    assert response.status == 200
    assert json.loads(response.text) == {
        "harnesses": [{"harness": "codex", "state": "unknown", "why": limits.NOT_RUNNING}]
    }


# ── the lines resource_status prints ────────────────────────────────────────


def _lines(caller: tuple[str, str] = (ME, ""), **gateway: object) -> list[str]:
    with (
        patch.object(tool.mcp_core, "require_strict_session_key", return_value=caller),
        patch.object(tool.mcp_core, "_get", **gateway) as get,
    ):
        lines = tool.harness_limits_lines()
    if caller[0]:
        assert get.call_args.kwargs["session_key"] == ME
    else:
        get.assert_not_called()
    return lines


def test_each_state_is_one_plain_line() -> None:
    rows = [
        {"harness": "codex", **_told(_answer())},
        {"harness": "kiro", **_told(_answer(credits="available"), NOW + 5)},
        {"harness": "claude", **limits.unknown(limits.NOT_REPORTED)},
    ]
    heading, codex, kiro, claude = _lines(return_value={"harnesses": rows})
    assert heading == (
        "\nPlan limits of each installed harness (room: no limit that covers every model is full, "
        "one model's own limit is not shown; over_plan: carry on, unless the person said to stay "
        "inside the plan; unknown is no warning: carry on, and handle a limit error if one comes):"
    )
    assert codex == (
        f"  codex: used_up until {FIVE_HOUR_RESET}; 5 hours: 100% used, resets {FIVE_HOUR_RESET}; "
        f"7 days: 58% used, resets {WEEKLY_RESET}; read 2026-12-25T23:00:00Z, 0 s before this answer"
    )
    assert kiro.startswith(
        "  kiro: over_plan (past the plan: more work may cost extra or be refused); 5 hours"
    )
    assert claude == "  claude: unknown (Kiro Crew cannot read its plan limits yet)"


@pytest.mark.parametrize(
    "gateway",
    [
        {"return_value": {"error": "nope"}},
        {"return_value": None},
        {"side_effect": OSError("down")},
    ],
)
def test_a_gateway_that_sends_none_costs_one_line(gateway: dict) -> None:
    assert _lines(**gateway) == [
        "\nPlan limits of each installed harness: unavailable (the gateway sent none)"
    ]


def test_an_unproven_caller_asks_nothing() -> None:
    assert "could not be verified" in _lines(caller=("", "no identity"))[0]
