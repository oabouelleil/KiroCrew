"""A follow-up on a harness that cannot start here now: the check before the gate.

A sub-agent's conversation stays on one harness, and the run records the one it asked for
(``SubagentInfo.backend``), so a continuation and a retry ask for it again. Since then a
policy may have denied it, or its program may be gone. The selection gate
(``members.select_provider_backend``) never raises, so it would start a denied harness's
follow-up on another one (harness-parity H3). This check runs first, by the rule and with
the codes ``/api/spawn`` refuses a new run's ``backend`` with, but for the two cases noted
below. ``agent.acp_failover`` is not read: it picks where a new run starts, and a
conversation cannot move.
"""

from __future__ import annotations

from typing import Any

from kiro_crew.agent_sdk import backend_install, backends
from kiro_crew.agent_sdk.drivers.acp import provider_label_for_backend
from kiro_crew.subagent_persistence import read_state


def recorded_harness_refusal(recorded: object, run_id: str, run: Any) -> tuple[str, str] | None:
    """``(code, error)`` when a follow-up on *recorded* cannot start here now, else ``None``.

    *recorded* is the backend the run asked for. A run that named none records none and is
    never refused. *run_id* is the run whose session the work is in: the conversation's
    first run, or the run a retry replaces. *run* is its record while it is in memory.
    Blocking: a probe can start a process and walk the file system.
    """
    if not isinstance(recorded, str):
        return None
    backend = backends.requested_kiro_pick(recorded, ()) or recorded
    allowed = backends.selectable_backend_values()
    if backend not in allowed:
        # A run whose harness was denied while it was queued ran where the gate put it. Its
        # follow-up works there too, as long as the gate would still put it there. A run in
        # memory that never got a session was denied before it started, because a policy is
        # applied only when the gateway starts. It has no conversation that could move, so
        # its retry starts where the gate puts it.
        lands_on = backends.fallback_backend()
        ran_on = getattr(run, "_session_provider", "") or (read_state(run_id) or {}).get("provider")
        if ran_on == provider_label_for_backend(lands_on) or (run is not None and not ran_on):
            backend = lands_on
    state = backend_install.probe_backend(backend) if backend in allowed else None
    if state is not None and (
        backend_install.startable_now(state)
        # Only ``claude`` itself is missing: Claude Code's adapter can carry its own copy.
        or state.missing_components == (backend_install.COMPONENT_CLAUDE_CODE_CLI,)
    ):
        return None
    # A policy, and a harness installed late, are read when the gateway starts. A restart
    # drops the record a retry needs, so what works after one is a continuation.
    if state is None:
        code = "unknown_backend"
        why = "is not available here (a policy denies it, or this version does not include it)"
        fix = (
            "Ask the administrator who manages this computer's policy to allow it, restart "
            "the gateway, then continue this run"
        )
    elif state.restart_required:
        code = "backend_restart_required"
        why = "was installed after the gateway started"
        fix = "Restart the gateway, then continue this run"
    else:
        code = "backend_not_installed"
        why = f"is not installed on this machine (missing: {', '.join(state.missing_components)})"
        how = state.install_command or state.install_instructions
        fix = f"Install it ({how}), then try again" if how else "Install it, then try again"

    from kiro_crew.acp_failover_chain import _available_backends
    from kiro_crew.crewmate_harness import harness_label

    return code, (
        f"{code}: this run's harness, {harness_label(backend)}, {why}. Nothing was started: "
        f"a follow-up or a retry never runs on another harness. {fix}. Or start a new run, "
        "with a summary of this one, on a backend that can start: "
        f"{', '.join(_available_backends()) or 'none here now'}."
    )
