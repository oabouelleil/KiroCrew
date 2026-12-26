"""The harness a Side Chat runs on: that of the chat it stands beside."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiohttp import web

from kiro_crew import chat_harness
from kiro_crew.dashboard.chat_utils import effective_session_key

if TYPE_CHECKING:
    from kiro_crew.dashboard.state import _ChatSlot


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
