"""The ``resource_status`` block that says how full each installed harness's plan is.

It reads ``GET /api/spawn/harness-limits`` under the strictly verified caller, as the
session-memory block does, and prints the gateway's own words.
"""

from __future__ import annotations

from collections.abc import Mapping

from kiro_crew import mcp_core

_LIMITS_HEADER = "Plan limits of each installed harness"


def _limits_line(row: Mapping[str, object]) -> str:
    harness, state = row.get("harness"), row.get("state")
    if state == "unknown":
        return f"  {harness}: unknown ({row.get('why')})"
    out = f"  {harness}: {state}"
    if row.get("until"):
        out += f" until {row['until']}"
    if state == "over_plan":
        out += " (past the plan: more work may cost extra or be refused)"
    windows = row.get("windows")
    for window in windows if isinstance(windows, list) else []:
        used = window.get("used")
        out += f"; {window.get('window')}: " + ("full" if used is None else f"{used}% used")
        if window.get("resets"):
            out += f", resets {window['resets']}"
    return out + f"; read {row.get('read_at')}, {row.get('age_seconds')} s before this answer"


def harness_limits_lines() -> list[str]:
    """One line per installed harness, or one saying why there is none. Never raises."""
    caller, _refusal = mcp_core.require_strict_session_key("")
    if not caller:
        return [f"\n{_LIMITS_HEADER}: unavailable (this caller's session could not be verified)"]
    try:
        payload = mcp_core._get("/api/spawn/harness-limits", session_key=caller, timeout=10)
    except Exception:
        payload = None
    rows = payload.get("harnesses") if isinstance(payload, Mapping) else None
    if not isinstance(rows, list):
        return [f"\n{_LIMITS_HEADER}: unavailable (the gateway sent none)"]
    return [
        f"\n{_LIMITS_HEADER} (room: no limit that covers every model is full, one model's own "
        "limit is not shown; over_plan: carry on, unless the person said to stay inside the "
        "plan; unknown is no warning: carry on, and handle a limit error if one comes):",
        *(_limits_line(row) for row in rows if isinstance(row, Mapping)),
    ]
