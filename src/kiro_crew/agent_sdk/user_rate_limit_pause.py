"""Whether the dashboard's automatic background one-liners pause for Kiro's per-user limit.

For the minute after Kiro answers a request with its per-user rate limit
(:mod:`kiro_crew.acp.user_rate_limit_errors` records it), the automatic chat title,
title refresh, tips and welcome suggestions send nothing: the limit counts every
request, so each would be throttled too and only add to the user's count. They also
send nothing while a spent usage limit of the Kiro plan holds until its reset
(:func:`kiro_crew.usage_limit_pause.hold_in_force`): every request before the reset
fails the same way. It lives in ``agent_sdk`` so those callers read the ACP layer
through this boundary (``scripts/check_agent_sdk_boundary.py``).
"""

from __future__ import annotations

from typing import Any

from kiro_crew.acp.user_rate_limit_errors import user_rate_limit_in_force
from kiro_crew.agent_sdk.backends import ACP_BACKEND_KAS, ACP_BACKEND_KIRO
from kiro_crew.usage_limit_pause import hold_in_force


def user_rate_limit_pauses_background(sessions: Any) -> bool:
    """Whether an automatic background one-liner on *sessions* should not send now.

    True only while the default harness is a Kiro one AND either inside the
    minute after a per-user frame or while Kiro's spent usage limit holds until its reset:
    a limit must not pause a request another harness's account would answer. On another
    harness they always send, through its own limit too: that limit can be one model's,
    and these small requests may run on another. An unreadable backend answers False,
    which keeps today's behaviour.

    The default harness answers, not the open background session's. After a move off
    Kiro that session can still be on it: its refused requests count towards the restart
    (``recycle_background``) that puts it on the new default, and a pause would not.
    """
    if not (user_rate_limit_in_force() or hold_in_force()):
        return False
    read = getattr(sessions, "_configured_bg_backend_raw", None)
    try:
        backend = read() if callable(read) else None
    except Exception:  # noqa: BLE001 - an unknown backend keeps today's behaviour
        return False
    return backend in (ACP_BACKEND_KIRO, ACP_BACKEND_KAS) and (
        user_rate_limit_in_force() or hold_in_force(backend=backend)
    )
