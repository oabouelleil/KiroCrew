"""The list of earlier tool calls that comes with a cold start's text replay."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Callable

from kiro_crew.agent_files import TOOL_LESS_AGENT_NAMES
from kiro_crew.context_assembly.replay import TOOL_POINTER_MAX_ROWS, replay_scale
from kiro_crew.dashboard.state import row_mid
from kiro_crew.history import TranscriptBusy
from kiro_crew.history_locks import lock_no_wait
from kiro_crew.history_schema import transcript_sort_key
from kiro_crew.messaging.dispatch import is_shared_session_key

if TYPE_CHECKING:
    from kiro_crew.dashboard.chat_runner import _ChatSlot, logger
    from kiro_crew.dashboard.chat_turn.regenerate_swap import regenerate_replaced_rows

#: Opens the list: how to get back what a call returned.
REPLAY_TOOL_CALLS_NOTE = (
    "[Of your earlier tool calls only this list is here. To use an old result, re-read a file "
    "you need (it may have changed since), and for any other output call get_chat_session with "
    "the session_key and that call's tool_call_id.]"
)
#: Seconds a start waits, for all it reads together, while another writer holds a transcript.
_LIST_WAIT_SECS = 1.0


def earlier_calls(
    log: Any, slot: _ChatSlot, session_key: str, window: int | None
) -> Callable[[int], str] | None:
    """What opens a cold start's replay: the list of the chat's tool calls, for ``replay_text``.

    A list longer than the characters it may have gets fewer lines until it fits, down to its
    heading and how many calls it leaves out, and is left out where not even those fit. Kiro
    Crew's own agents without tools and a conversation others read get no list, and a read
    that fails costs the list, never the replay.
    """
    if slot.agent in TOOL_LESS_AGENT_NAMES or is_shared_session_key(session_key):
        return None
    replaced = {row_mid(row) for row in regenerate_replaced_rows(slot)} - {None}

    def opening(chars: int) -> str:
        room = round(TOOL_POINTER_MAX_ROWS * replay_scale(window))
        deadline = time.monotonic() + _LIST_WAIT_SECS
        try:
            while chars > 0:
                lists = _replay_call_lists(log, session_key, replaced, room, deadline)
                text = "\n\n".join([REPLAY_TOOL_CALLS_NOTE, *lists, ""]) if lists else ""
                if len(text) <= chars:
                    return text
                if not room:
                    break
                # In proportion, for few tries: each one reads the chat again.
                room = room * chars // len(text)
        except Exception:
            logger.debug("Session replay: tool calls failed for %s", session_key, exc_info=True)
        return ""

    return opening


def _replay_call_lists(
    log: Any, session_key: str, replaced: set[str | None], room: int, deadline: float
) -> list[str]:
    """The list of the chat's own calls, behind that of each chat it was forked from.

    The chat's own calls take the *room* first. A fork copies messages and no tool rows, so
    the calls made for a message it still holds are listed under the key of the chat they
    were made in. The *replaced* rows of a Regenerate are left out, as the replay leaves them.
    """
    from kiro_crew.dashboard.chat_fork import _fork_copies  # circular: chat_fork -> chat_runner

    held: set[str | None] = set()

    def own(rows: list[dict]) -> list[dict]:
        rows = [row for row in rows if row_mid(row) not in replaced]
        held.update({row_mid(row) for row in rows} - {None})
        return rows

    def made_for_held(rows: list[dict]) -> list[dict]:
        # A parent goes on after the split: what it did since is no part of this chat.
        rows = [row for row in rows if transcript_sort_key(row.get("ts") or "") <= split]
        kept: list[dict] = []
        calls: list[dict] = []
        opener_held = False
        for row in [*rows, {"role": "user"}]:
            if not _fork_copies(row):
                calls.append(row)
                continue
            row_held = row_mid(row) in held
            # Calls belong to the reply after them; a stopped turn has only what opened it.
            if row_held if row["role"] == "assistant" else opener_held:
                kept += calls
            calls, opener_held = [], row_held
        return kept

    lists: list[str] = []
    keep = own
    for key, split in [(session_key, (1, 0.0)), *_fork_parents(log, session_key)]:
        if room >= 0 and (text := _listed_calls(log, key, keep, room, deadline)):
            lists.insert(0, text)
            room -= text.count("\n")
        if not held:
            break
        keep = made_for_held
    return lists


def _listed_calls(
    log: Any, key: str, keep: Callable[[list[dict]], list[dict]], room: int, deadline: float
) -> str:
    """The list of the chat *key*, or ``""`` if its transcript is still held at *deadline*.

    It never waits inside a lock: the replay's own read of the messages needs the same one.
    """
    from kiro_crew.context import build_tool_pointers  # circular: context -> chat

    while True:
        try:
            with lock_no_wait():
                return build_tool_pointers(log, key, keep=keep, max_rows=room)
        except TranscriptBusy:
            if time.monotonic() >= deadline:
                return ""
        time.sleep(0.05)


def _fork_parents(log: Any, session_key: str) -> Iterator[tuple[str, tuple[int, float]]]:
    """Up to three chats *session_key* was forked from, the nearest first, each with when.

    It ends at a chat of another workspace, whose calls ``get_chat_session`` would refuse.
    """
    meta = log.get_metadata(session_key)
    workspace = meta.get("workspace") or "default"
    for _ in range(3):
        parent = meta.get("forked_from")
        if not isinstance(parent, str) or not parent:
            return
        split = transcript_sort_key(meta.get("created_at"))
        meta = log.get_metadata(parent)
        if (meta.get("workspace") or "default") != workspace:
            return
        yield parent, split
