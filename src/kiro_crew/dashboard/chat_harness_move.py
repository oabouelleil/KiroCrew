"""The owner's yes, or no, to go on with the default harness in a chat that stays on another.

``POST /api/chat/harness-move`` with ``{"slot", "to"}`` keeps the yes
(:mod:`kiro_crew.chat_harness`): the chat's next message starts a session on the default,
with the older messages as text. ``{"slot", "stay": true}`` takes it back, until the
default has finished an answer; one that runs at that moment does not count. *to* is the
default the page showed, so a press on a page that is behind moves nothing.

The press sends a chat's messages to another company. So only the machine's owner may do
it (``chat_harness.move`` in ``shared_crew.teammate_rules``), in the gateway's own
dashboard, and not in a chat that holds other people's messages.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from aiohttp import web

from kiro_crew import chat_harness
from kiro_crew.agent_sdk.backends import backend_to_stored
from kiro_crew.dashboard.chat_utils import effective_session_key, subagents_attached_async
from kiro_crew.dashboard.handlers._shared import (
    read_bounded_json,
    require_owner_dashboard_request,
)
from kiro_crew.dashboard.instance_pane_marker import relayed_by_pane
from kiro_crew.dashboard.slot_ownership import slot_not_found
from kiro_crew.dashboard.state_parts.slot_transcript import load_window_off_loop
from kiro_crew.messaging.link import is_channel_session_key
from kiro_crew.shared_crew import participants
from kiro_crew.shared_crew.attribution import others_wrote
from kiro_crew.shared_crew.owner import owner_principal_ids

if TYPE_CHECKING:
    from kiro_crew.dashboard.state import DashboardState, _ChatSlot

logger = logging.getLogger(__name__)

_ACTION = "chat_harness.move"


def helper_harness(slot: _ChatSlot | None, default: str) -> str:
    """The harness a Side Chat of *slot*'s chat runs on: the chat's own."""
    if slot is None:
        return default
    session_key = effective_session_key(slot)
    chat_harness.note_tab(slot.key, session_key)
    return chat_harness.stays_on(session_key, default) or default


def asked_helper_harness(request: web.Request, default: str) -> str:
    """:func:`helper_harness` of the chat ``?slot=`` names. An app is told of no chat."""
    name = "" if request.get("app", "") else request.query.get("slot", "")
    return helper_harness(request.app["state"]._slots.get(name), default)


def slot_field(
    state: DashboardState, slot: _ChatSlot, links: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """``stays_on`` of a slot row, or ``None`` for a chat whose last answer is the default's.

    ``moving`` says that the next message goes to the default. ``blocked`` says why the
    chat can't be moved: a chat app is linked to it (``channel``), or other people wrote
    in it (``people``).
    """
    config = getattr(state.sessions, "_cfg", None)
    if config is None:
        return None
    default, session_key = config.agent.acp_backend, effective_session_key(slot)
    record = chat_harness.last_ran_elsewhere(session_key, default)
    if record is None:
        return None
    field: dict[str, Any] = {
        "harness": backend_to_stored(record.harness),
        "default": backend_to_stored(default),
    }
    if chat_harness.stays_on(session_key, default) is None:
        field["moving"] = True
    elif links or is_channel_session_key(session_key):
        field["blocked"] = "channel"
    elif _others_took_part(state, slot):
        field["blocked"] = "people"
    return field


def _others_took_part(state: DashboardState, slot: _ChatSlot) -> bool:
    """Whether someone but the owner is in the chat's list of people. Reads no message."""
    owner = owner_principal_ids(state.owner_id)
    people = participants.ordered(slot)
    return participants.dropped(slot) > 0 or any(person["id"] not in owner for person in people)


async def _work_runs(state: DashboardState, slot: _ChatSlot) -> bool:
    """Whether a sub-agent or a background command runs in the chat.

    A change of harness replaces the chat's program, which would end them.
    """
    from kiro_crew.agent_sdk.background_tasks import STORE, provider_session

    session_key = effective_session_key(slot)
    if await subagents_attached_async(state, slot, session_key, _ACTION):
        return True
    session_id, _backend = provider_session(state.sessions.get_provider(session_key))
    return bool(session_id and STORE.running(session_id))


def _refused(error: str, code: str) -> web.Response:
    return web.json_response({"error": error, "code": code}, status=409)


async def api_chat_harness_move(request: web.Request) -> web.Response:
    """POST /api/chat/harness-move (module docstring)."""
    from kiro_crew.dashboard.state_parts.slots_frame import _slot_link_projection

    denied = await require_owner_dashboard_request(request, _ACTION, host_only=True)
    if denied is not None:
        return denied
    if relayed_by_pane(request):
        return web.json_response(
            {"error": "do this in the gateway's own dashboard", "code": "owner_only"}, status=403
        )
    body, err = await read_bounded_json(request)
    if err is not None:
        return err
    assert body is not None
    state: DashboardState = request.app["state"]
    name = body.get("slot")
    slot = state._slots.get(name) if isinstance(name, str) else None
    if slot is None:
        return slot_not_found()
    default, session_key = state.sessions._cfg.agent.acp_backend, effective_session_key(slot)
    stay = body.get("stay") is True
    if not stay and body.get("to") != backend_to_stored(default):
        return _refused(
            "The default harness has changed. Nothing was moved. Please look again.",
            "default_harness_changed",
        )
    field = slot_field(state, slot, _slot_link_projection(state, slot)[0])
    if field is None:
        return web.json_response({"ok": True, "moved": 0})
    await load_window_off_loop(slot)
    if not stay and ("blocked" in field or others_wrote(slot, owner_id=state.owner_id)):
        return _refused(
            "This chat can't move, because other people wrote in it. Start a new one instead.",
            "chat_move_not_offered",
        )
    if await _work_runs(state, slot):
        return _refused(
            "Something still runs in this chat. Stop it, or wait until it's done.",
            "chat_work_running",
        )
    if stay:
        chat_harness.stay(session_key)
    else:
        chat_harness.follow_default(session_key, default)
    logger.info("The owner chose where chat %s goes on: stay=%s, %s", slot.key, stay, field)
    state.push_slots_update()
    return web.json_response({"ok": True, "moved": 0 if stay else 1})
