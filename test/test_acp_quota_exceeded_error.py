"""A plan limit that comes back as the Agent Client Protocol's proposed "Quota exceeded" error.

Its code is ``-32003`` and its ``data`` may name the reset
(https://agentclientprotocol.com/rfds/quotas-and-limits). Pinned here:

* the code alone makes the error a final usage limit, whatever its sentence says: it is
  never retried as a throttle, and the person reads the provider's sentence, not ``data``;
* the reset is ``data.resetsAt``, the later one when two windows are full. A reset that is
  missing or cannot be right is unknown, never guessed from the sentence;
* a TaskRunner step waits for a known reset and stops at once without one;
* a short burst, another code, a limit without the code and Kiro's own limit are read by
  their own rules.

Each named frame was recorded from codex-acp 2.15.0 or claude-agent-acp 0.119.2 in front of
a stand-in provider, less its ``rateLimit.unifiedWindows``.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from usage_limit_fakes import kas_402_error

from kiro_crew import limit_reset, usage_limit_pause
from kiro_crew.acp import structured_error_data
from kiro_crew.acp.client import AcpError, _raise_acp_error
from kiro_crew.acp.types import ACP_BACKEND_CLAUDE, ACP_BACKEND_CODEX, ACP_BACKEND_KAS
from kiro_crew.dashboard.chat_runner import _terminal_error_meta
from kiro_crew.taskq.adapters import http as adapter_http
from kiro_crew.taskq.adapters.acp_provider import classify
from kiro_crew.taskq.dependency import KIND_QUOTA_EXHAUSTED, KIND_RATE_LIMITED
from kiro_crew.testing.clock import ManualClock

CODEX_PLAN = {
    "code": -32003,
    "message": "You\u2019ve hit your usage limit. Visit https://chatgpt.com/settings/usage to "
    "purchase more credits or try again at 6:34 PM.",
    "data": {"poolId": "codex", "meterId": "primary", "resetsAt": "2026-12-25T18:34:30.000Z"},
}
CODEX_SPEND_CAP = {
    "code": -32003,
    "message": "You hit your spend cap set in your workspace. Increase your spend cap to continue.",
    "data": {"poolId": "credits"},
}
CLAUDE_FIVE_HOUR = {
    "code": -32003,
    "message": "You've hit your 5-hour limit \u00b7 resets 6:32pm (UTC)",
    "data": {
        "poolId": "plan",
        "meterId": "five_hour",
        "resetsAt": "2026-12-25T18:32:31.000Z",
        "errorKind": "rate_limit",
        "rateLimit": {
            "status": "rejected",
            "resetsAt": 1798223551,
            "rateLimitType": "five_hour",
            "overageStatus": "rejected",
            "overageDisabledReason": "org_level_disabled",
            "isUsingOverage": False,
        },
    },
}
CLAUDE_MODEL_WEEK = {
    "code": -32003,
    "message": "You've hit your Fable limit \u00b7 resets Dec 28, 4:34pm (UTC). Switch to another "
    "model to continue.",
    "data": {
        "poolId": "plan",
        "meterId": "seven_day_overage_included",
        "resetsAt": "2026-12-28T16:34:30.000Z",
        "errorKind": "rate_limit",
        "rateLimit": {
            "status": "rejected",
            "resetsAt": 1798475670,
            "rateLimitType": "seven_day_overage_included",
            "isUsingOverage": False,
        },
    },
}
# The sentence and ``rateLimit`` name the 5-hour window, which opens three days too early.
CLAUDE_BOTH_WINDOWS_FULL = {
    "code": -32003,
    "message": "You've hit your 5-hour limit \u00b7 resets 6:34pm (UTC)",
    "data": {
        "poolId": "plan",
        "meterId": "seven_day",
        "resetsAt": "2026-12-28T16:34:30.000Z",
        "errorKind": "rate_limit",
        "rateLimit": {
            "status": "rejected",
            "resetsAt": 1798223670,
            "rateLimitType": "five_hour",
            "isUsingOverage": False,
        },
    },
}
CLAUDE_SPEND_LIMIT = {
    "code": -32003,
    "message": "You're out of usage credits",
    "data": {
        "poolId": "extra_usage",
        "meterId": "monthly_cap",
        "errorKind": "rate_limit",
        "rateLimit": {
            "status": "rejected",
            "rateLimitType": "overage",
            "overageStatus": "rejected",
            "overageDisabledReason": "out_of_credits",
            "isUsingOverage": False,
        },
    },
}


def _epoch(instant: str | None) -> float | None:
    return None if instant is None else datetime.fromisoformat(instant).timestamp()


NOW = _epoch("2026-12-25T17:00:00+00:00")


@pytest.fixture(autouse=True)
def _every_reader_stands_at_now(monkeypatch):
    clock = ManualClock(start=NOW)
    clock.install(monkeypatch, limit_reset, time=False, datetime=True)
    clock.install(monkeypatch, usage_limit_pause)
    clock.install(monkeypatch, adapter_http)
    # Absent on a tree without this reader, where these tests must still run, and fail.
    if hasattr(structured_error_data, "time"):
        clock.install(monkeypatch, structured_error_data)
    usage_limit_pause.reset_state()
    yield
    usage_limit_pause.reset_state()


def _raised(frame: dict, backend: str) -> AcpError:
    with pytest.raises(AcpError) as caught:
        _raise_acp_error(frame, None, backend=backend)
    return caught.value


@pytest.mark.parametrize(
    ("backend", "frame", "reset"),
    [
        pytest.param(ACP_BACKEND_CODEX, CODEX_PLAN, "2026-12-25T18:34:30+00:00", id="codex-plan"),
        pytest.param(ACP_BACKEND_CODEX, CODEX_SPEND_CAP, None, id="codex-spend-cap"),
        pytest.param(
            ACP_BACKEND_CLAUDE, CLAUDE_FIVE_HOUR, "2026-12-25T18:32:31+00:00", id="claude-5-hour"
        ),
        pytest.param(
            ACP_BACKEND_CLAUDE,
            CLAUDE_MODEL_WEEK,
            "2026-12-28T16:34:30+00:00",
            id="claude-one-models-week",
        ),
        pytest.param(
            ACP_BACKEND_CLAUDE,
            CLAUDE_BOTH_WINDOWS_FULL,
            "2026-12-28T16:34:30+00:00",
            id="claude-both-windows-full",
        ),
        pytest.param(ACP_BACKEND_CLAUDE, CLAUDE_SPEND_LIMIT, None, id="claude-spend-limit"),
        pytest.param(
            "other", {"code": -32003, "message": "Quota exceeded"}, None, id="any-other-agent"
        ),
    ],
)
class TestAQuotaErrorIsAFinalLimit:
    def test_it_is_not_retried_and_keeps_the_exact_reset(self, backend, frame, reset):
        exc = _raised(frame, backend)
        assert exc.usage_limit is True
        assert exc.transient is False
        assert exc.usage_limit_reset_at == _epoch(reset)

    def test_the_person_reads_the_providers_sentence(self, backend, frame, reset):
        text = str(_raised(frame, backend))
        assert text.startswith(frame["message"])
        assert "Retrying will not help until the limit resets." in text
        assert "poolId" not in text

    def test_the_row_and_the_background_passes_take_the_same_reset(self, backend, frame, reset):
        row = _terminal_error_meta(_raised(frame, backend))
        assert row == {"kind": "usage_limit", **({"reset_at": reset} if reset else {})}
        assert usage_limit_pause.hold_until(NOW) == _epoch(reset)

    def test_a_task_step_waits_for_a_known_reset_and_stops_without_one(self, backend, frame, reset):
        signal = classify(_raised(frame, backend))
        assert signal is not None and signal.kind == KIND_QUOTA_EXHAUSTED
        assert signal.retry_at == _epoch(reset)
        assert signal.terminal is (reset is None)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(None, id="no-data"),
        pytest.param({"poolId": "plan"}, id="no-reset"),
        pytest.param({"resetsAt": None}, id="null"),
        pytest.param({"resetsAt": "soon"}, id="malformed"),
        pytest.param({"resetsAt": "2026-12-25T18:32:31"}, id="no-zone"),
        pytest.param({"resetsAt": "2026-12-25T16:59:59.000Z"}, id="in-the-past"),
        pytest.param({"resetsAt": "2027-01-03T17:00:01.000Z"}, id="over-eight-days-ahead"),
    ],
)
def test_a_reset_that_is_missing_or_cannot_be_right_is_unknown(data):
    # The sentence says "resets 6:32pm", so a guess from it would show here.
    exc = _raised({**CLAUDE_FIVE_HOUR, "data": data}, ACP_BACKEND_CLAUDE)
    assert exc.usage_limit is True
    assert exc.transient is False
    assert exc.usage_limit_reset_at is None
    assert _terminal_error_meta(exc) == {"kind": "usage_limit"}
    assert usage_limit_pause.hold_until(NOW) is None
    signal = classify(exc)
    assert signal is not None and signal.terminal is True


class TestEverythingElseKeepsItsOwnRule:
    @pytest.mark.parametrize(
        ("backend", "frame"),
        [
            (
                ACP_BACKEND_CODEX,
                {"code": -32603, "message": "rate limit exceeded: Please try again in 11.054s."},
            ),
            (
                ACP_BACKEND_CLAUDE,
                {
                    "code": -32603,
                    "message": "Internal error: API Error: Request rejected (429) \u00b7 This "
                    "request would exceed your account's rate limit. Please try again later.",
                    "data": {"errorKind": "rate_limit"},
                },
            ),
        ],
        ids=["codex", "claude"],
    )
    def test_a_short_burst_is_retried(self, backend, frame):
        exc = _raised(frame, backend)
        assert exc.usage_limit is False
        assert exc.transient is True and exc.throttle is True
        signal = classify(exc)
        assert signal is not None and signal.kind == KIND_RATE_LIMITED

    @pytest.mark.parametrize(
        "frame",
        [
            {"code": -32000, "message": "Authentication required"},
            {"code": -32002, "message": "Resource not found", "data": {"sessionId": "gone"}},
            {"code": -32602, "message": "Invalid params"},
        ],
        ids=["sign-in", "unknown-session", "invalid-params"],
    )
    def test_another_code_is_no_limit(self, frame):
        assert _raised(frame, ACP_BACKEND_CLAUDE).usage_limit is False

    def test_a_limit_without_the_code_is_read_from_its_sentence(self):
        frame = {
            "code": -32603,
            "message": "Internal error: You've hit your 5-hour limit \u00b7 resets 6:32pm (UTC)",
            "data": {"errorKind": "rate_limit"},
        }
        exc = _raised(frame, ACP_BACKEND_CLAUDE)
        assert exc.usage_limit is True
        assert exc.usage_limit_reset_at == _epoch("2026-12-25T18:32:00+00:00")
        signal = classify(exc)
        assert signal is not None and signal.retry_at == exc.usage_limit_reset_at

    @pytest.mark.parametrize(
        ("backend", "frame", "kind"),
        [
            (
                ACP_BACKEND_CLAUDE,
                {
                    "code": -32603,
                    "message": "Internal error: You've hit your 5-hour limit",
                    "data": {"errorKind": "rate_limit"},
                },
                KIND_RATE_LIMITED,
            ),
            # A reset beside another code is not read.
            (ACP_BACKEND_CODEX, {**CODEX_PLAN, "code": -32603}, None),
        ],
        ids=["claude", "codex"],
    )
    def test_without_the_code_or_a_reset_a_task_step_does_not_stop_at_once(
        self, backend, frame, kind
    ):
        exc = _raised(frame, backend)
        assert exc.usage_limit is True
        assert exc.usage_limit_reset_at is None
        # A signal of this kind waits and tries again; none leaves the step its own retries.
        signal = classify(exc)
        assert (signal and signal.kind) == kind

    def test_a_kiro_limit_still_reads_its_reset_from_usage(self):
        exc = _raised(kas_402_error("You've reached your hourly usage limit."), ACP_BACKEND_KAS)
        assert exc.usage_limit is True and exc.kiro_usage_limit is True
        assert exc.usage_limit_reset_at is None
        assert usage_limit_pause.take_refresh_request() is True
        # Not a final limit for a task step yet: its next attempt reads usage again.
        assert classify(exc) is None
