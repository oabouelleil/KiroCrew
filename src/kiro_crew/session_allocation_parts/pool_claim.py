"""The checks a warm-pool claim makes, and the model checks before it switches the process.

``get_or_create`` imports these and stays the path callers and tests import them
from. None is a ``SessionAllocationService`` member.
"""

from __future__ import annotations

import asyncio
from typing import Any, cast

from kiro_crew import model_scope
from kiro_crew.agent_sdk.backends import ACP_BACKENDS_MODEL_AT_LAUNCH
from kiro_crew.config.loader import template_model_pin


async def _session_runs_remotely(session_key: str) -> bool:
    """Whether this session is bound to a remote session environment.

    Fails closed: an unreadable choice record answers True, so the session
    cold-starts and the runtime seam reports the error instead of a warm local
    engine quietly serving it.
    """
    from kiro_crew.session_environment import session_runs_remotely

    return await asyncio.to_thread(session_runs_remotely, session_key)


async def _revalidated_pin(provider: Any, model: str, deps: Any) -> str:
    """*model* in the spelling a fresh backend answer serves it under, else ``""``.

    A probe that fails or answers nothing is no evidence of entitlement, so it
    keeps the snapshot's verdict (``""``), as the cold-start withhold does.
    """
    try:
        rows = await cast(Any, provider).client.refresh_available_models()
        fresh = deps.advertised_model_ids(rows)
    except Exception:  # noqa: BLE001 - a failed probe keeps the snapshot verdict
        return ""
    if not fresh:
        return ""
    if not deps.model_is_unusable(model, fresh):
        return model
    return deps.resolve_pin_spelling(model, fresh, provider)


def _pool_template_pick(cfg: Any, pool_agent: str, provider: Any, deps: Any) -> str:
    """The pool template's ``templates.<name>.model`` scoped to *provider*'s harness.

    ``""`` when the pool runs the built-in template, when no pick is set, and when
    the harness cannot claim the pick: the factory's fallback then launched the
    warm process on the spec pin.
    """
    if not pool_agent or pool_agent == "kirocrew":
        return ""
    pick = template_model_pin(cfg, pool_agent)
    if not pick:
        return ""
    namespace = deps.provider_model_namespace(provider)
    return model_scope.scoped_pin(pick, namespace, source=f"templates.{pool_agent}.model")


def _model_is_a_launch_argument(provider: Any) -> bool:
    """Whether *provider*'s harness reads its model at launch, so a switch relaunches it."""
    backend = getattr(getattr(provider, "client", None), "backend", None)
    return isinstance(backend, str) and backend in ACP_BACKENDS_MODEL_AT_LAUNCH
