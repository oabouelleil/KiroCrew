"""The harness each chat stays on when ``agent.acp_backend`` changes.

A chat goes on with the harness that gave its last finished answer until the owner
says that it may go on with the new default. One record per chat holds both facts:

* ``harness``: who gave that answer. Until a chat's first finished answer, who gave
  its first output.
* ``follow``: the harness the owner agreed to go on with, by name. It counts only
  while that harness is the default, so a later change of the default moves no chat.

:func:`stays_on` is the one question. The selection gate
(``members.select_provider_backend``) asks it last, after a required run, a pick and a
Bot's pin. :func:`refuse_unstartable` runs before the gate (harness-parity H17): when
the chat's harness cannot start here, the chat is refused, never handed to another one.

Dashboard chats, chat-app conversations and scheduled jobs that keep one chat have a
record. A Bot, its workers, a chat created on a named harness, an app's chat, a
sub-agent and a chat in a remote workspace have none and work without it.

The records are read once, before any session starts, so the gate opens no file.
``chat-harness/chats.json`` in the config dir keeps them across restarts, in a directory
the agent file tools and the OS sandbox both fence. The session map fills them once;
after that a record alone decides. So after a while on a version without records, a
chat goes back to the harness it was on before. Only a process that called
:func:`load`, the gateway, keeps records; in any other one no chat has any.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from kiro_crew.agent_sdk import backend_install, backends
from kiro_crew.agent_sdk.drivers.acp import provider_label_for_backend
from kiro_crew.atomic_write import atomic_write
from kiro_crew.background_backend import background_backend_for
from kiro_crew.config import live
from kiro_crew.config.paths import config_dir
from kiro_crew.constants import is_owner_minted_session_key
from kiro_crew.crewmate_harness import CrewmateHarnessUnavailable, harness_label
from kiro_crew.history_files import transcript_stem
from kiro_crew.history_schema import transcript_sort_key
from kiro_crew.messaging.link import canonical_key, is_channel_session_key
from kiro_crew.owner_only_files import mkdirs_owner_only
from kiro_crew.session_map import SESSION_MAP_FILENAME
from kiro_crew.transcript_count import message_row

if TYPE_CHECKING:
    from kiro_crew.history import ConversationLog
    from kiro_crew.session_map import SessionMap

logger = logging.getLogger(__name__)

#: The fenced directory (``security.paths_lists`` and ``sandbox_leaves`` name it too).
CHAT_HARNESS_DIR = "chat-harness"
CHAT_HARNESS_FILE = "chats.json"

#: Far above a hundred thousand records; a larger file was not written here.
_MAX_FILE_BYTES = 32 * 1024 * 1024

#: The code a refused chat carries. Its own, so the page can offer the way on.
CHAT_HARNESS_UNAVAILABLE_CODE = "chat_harness_unavailable"

#: Why a chat's harness cannot start here now.
NOT_ALLOWED = "not_allowed"
NOT_INSTALLED = "not_installed"
RESTART_REQUIRED = "restart_required"


class ChatHarness(NamedTuple):
    """One chat's record; both fields are runtime backend ids."""

    harness: str
    follow: str = ""


_records: dict[str, ChatHarness] | None = None
#: The harness that spoke last in a chat, while it has not finished an answer there.
_speaking: dict[str, str] = {}
#: The chat behind a tab, for the Side Chats whose keys name the tab: a job's or a
#: linked conversation's turns run under another key than their tab's.
_chat_of_tab: dict[str, str] = {}
#: Whether memory holds a change the file does not.
_unsaved = False
_save_lock = threading.Lock()


class ChatHarnessUnavailable(CrewmateHarnessUnavailable):
    """The harness a chat stays on cannot start here, so its turn is refused.

    The text is for the person: a chat app and a job's run show it as it is, and the
    dashboard words its own card from the three fields.
    """

    code = CHAT_HARNESS_UNAVAILABLE_CODE
    user_worded = True
    #: A loop counts it as a start that failed, not as a turn that did.
    session_start_failed = True

    def __init__(self, session_key: str, backend: str, default: str, reason: str) -> None:
        self.crew = ""
        self.stored = backends.backend_to_stored(backend)
        self.default = backends.backend_to_stored(default)
        self.reason = reason
        own, new = harness_label(self.stored), harness_label(self.default)
        key = canonical_key(session_key)
        why, fix = {
            NOT_ALLOWED: ("isn't allowed on this computer any more", ""),
            NOT_INSTALLED: ("isn't installed on this computer any more", ""),
            RESTART_REQUIRED: (
                "was installed after Kiro Crew started",
                "Restart Kiro Crew, then try again. ",
            ),
        }[reason]
        if is_channel_session_key(key):
            text = (
                f"This thread runs on {own}, which can't start right now. Nothing was sent. "
                f"Start a new conversation to go on with {new}."
            )
        elif key.startswith("cron:"):
            text = (
                f"This job's chat runs on {own}, which {why}. Nothing was sent. {fix}"
                f"To go on with {new}, open the job's chat from Schedule and move it."
            )
        else:
            text = (
                f"This chat runs on {own}, which {why}. Nothing was sent. {fix}"
                f"To go on with {new}, move the chat in its model menu, or start a new one."
            )
        RuntimeError.__init__(self, text)


def _runtime_id(backend: str) -> str:
    """*backend*, with the removed Kiro CLI harness read as KAS, as a load reads it."""
    return backends.requested_kiro_pick(backend, ()) or backends.ACP_BACKEND_KAS


def chat_of(session_key: str) -> str:
    """The chat *session_key* belongs to, as its record names it: the chat's slot key.

    A Side Chat (``side:<tab>:<n>``) belongs to the chat it stands beside.
    """
    beside = session_key.startswith("side:")
    if beside:
        session_key = session_key.split(":", 1)[1].rsplit(":", 1)[0]
    chat = transcript_stem(canonical_key(session_key))
    while chat.startswith("dashboard_"):
        chat = chat.removeprefix("dashboard_")
    return _chat_of_tab.get(chat, chat) if beside else chat


def note_tab(tab: str, session_key: str) -> None:
    """Note that the turns of *tab* run on *session_key*, before a Side Chat starts."""
    _chat_of_tab[chat_of(tab)] = chat_of(session_key)


def _keeps_record(session_key: str) -> bool:
    """Whether *session_key*, a live key or a transcript's stem, names a kind with a record."""
    from kiro_crew.cron_service.identity import is_stateless_cron_run_key

    key = canonical_key(session_key)
    if key.startswith(("cron:", "cron_")):
        return not is_stateless_cron_run_key(key)
    return is_owner_minted_session_key(key) or is_channel_session_key(key)


def _decided_elsewhere(chat: str) -> bool:
    """Whether a Bot's harness or a pick decides where *chat* runs."""
    from kiro_crew.members import (
        is_crewmate_worker_session,
        is_member_session_key,
        session_backend_pick,
    )

    return (
        is_member_session_key(chat)
        or is_crewmate_worker_session(chat)
        or session_backend_pick(chat) is not None
    )


def last_ran_elsewhere(session_key: str | None, default: str) -> ChatHarness | None:
    """The record of a chat whose last answer is from another harness than *default*."""
    if not _records or not session_key:
        return None
    chat = chat_of(session_key)
    record = _records.get(chat)
    if record is None or record.harness == _runtime_id(default) or _decided_elsewhere(chat):
        return None
    return record


def stays_on(session_key: str | None, default: str) -> str | None:
    """The harness *session_key*'s chat stays on while *default* is configured, else ``None``."""
    record = last_ran_elsewhere(session_key, default)
    return None if record is None or record.follow == _runtime_id(default) else record.harness


def has_record(session_key: str) -> bool:
    """Whether *session_key*'s chat has a recorded harness."""
    return bool(_records) and chat_of(session_key) in (_records or {})


def harnesses_stayed_on(default: str) -> set[str]:
    """Every harness a chat stays on while *default* is configured."""
    return {own for chat in list(_records or {}) if (own := stays_on(chat, default)) is not None}


def helpers_run_elsewhere(session_key: str, config: Any = None) -> bool:
    """Whether background helpers would read the chat on another harness than its last answer's.

    They run on the default of *config*, or of the live configuration, unless a background
    policy names another harness. A default nobody can read is taken for another one. The
    owner's yes alone changes nothing here, because it can still be taken back.
    """
    if not has_record(session_key):
        return False
    config = config if config is not None else live.snapshot()
    if config is None:
        return True
    default = config.agent.acp_backend
    record = last_ran_elsewhere(session_key, default)
    return record is not None and record.harness != background_backend_for(config.agent, default)


def refusal(session_key: str | None, config: Any) -> ChatHarnessUnavailable | None:
    """What :func:`refuse_unstartable` would raise under *config*, or ``None``."""
    try:
        refuse_unstartable(session_key, config.agent.acp_backend)
    except ChatHarnessUnavailable as exc:
        return exc
    except AttributeError:  # no readable default: the caller keeps its own answer
        pass
    return None


def refuse_unstartable(session_key: str | None, default: str) -> None:
    """Raise :class:`ChatHarnessUnavailable` when the harness the chat stays on cannot start.

    Reads the install check's last answer (:func:`refresh_install_check`) and never runs
    one, so the event loop may call it. With no answer the start itself decides.
    """
    backend = stays_on(session_key, default)
    if backend is None:
        return
    if backend not in backends.selectable_backends():
        raise ChatHarnessUnavailable(str(session_key), backend, default, NOT_ALLOWED)
    state = backend_install.last_answer(backend)
    # Claude Code's adapter can carry its own copy of ``claude``.
    if (
        state is None
        or backend_install.startable_now(state)
        or state.missing_components == (backend_install.COMPONENT_CLAUDE_CODE_CLI,)
    ):
        return
    reason = RESTART_REQUIRED if state.restart_required else NOT_INSTALLED
    raise ChatHarnessUnavailable(str(session_key), backend, default, reason)


def refresh_install_check(session_key: str | None, config: Any) -> None:
    """Check whether the harness the chat stays on is installed. Blocking."""
    backend = stays_on(session_key, config.agent.acp_backend)
    if backend is not None:
        backend_install.probe_backend(backend)


def note_output(session_key: str, backend: str) -> str | None:
    """Note that *backend* speaks in the chat, which holds the chat's text now.

    A chat with no record gets one. Returns *backend*'s stored id when another harness
    spoke last, so the chat can say where it changed. A restart forgets who spoke last
    without finishing an answer, so such a chat can say it twice.
    """
    if _records is None:
        return None
    chat, harness = chat_of(session_key), _runtime_id(backend)
    record = _records.get(chat)
    if record is None:
        _put(session_key, ChatHarness(harness))
        return None
    before = _speaking.pop(chat, record.harness)
    if harness != record.harness:
        _speaking[chat] = harness
    return backends.backend_to_stored(harness) if harness != before else None


def note_answer(session_key: str, backend: str, default: str) -> None:
    """Record that *backend* finished an answer in the chat, and drop a yes that is settled."""
    if _records is None:
        return
    harness = _runtime_id(backend)
    record = _records.get(chat_of(session_key))
    if (
        record is not None
        and harness not in (record.harness, record.follow)
        and record.harness != _runtime_id(default)
    ):
        return  # The owner took the yes back while this answer ran: the chat stays.
    waiting = record is not None and record.follow == _runtime_id(default) != harness
    _put(session_key, ChatHarness(harness, record.follow if record and waiting else ""))


def follow_default(session_key: str, default: str) -> None:
    """Keep the owner's yes: the chat goes on with *default* from its next message on."""
    _change_follow(session_key, _runtime_id(default))


def stay(session_key: str) -> None:
    """Take the yes back."""
    _change_follow(session_key, "")


def _change_follow(session_key: str, follow: str) -> None:
    record = (_records or {}).get(chat_of(session_key))
    if record is not None:
        _put(session_key, record._replace(follow=follow))


def copy_record(source_key: str, target_key: str) -> None:
    """Give a fork its parent's record."""
    record = (_records or {}).get(chat_of(source_key))
    if record is not None:
        _put(target_key, record)


def forget(session_key: str) -> None:
    """Drop the record of a deleted chat."""
    if _records is not None and _records.pop(chat_of(session_key), None) is not None:
        _save_soon()


def _put(session_key: str, record: ChatHarness) -> None:
    chat = chat_of(session_key)
    if _records is None or not _keeps_record(session_key) or _decided_elsewhere(chat):
        return
    if _records.get(chat) != record or _unsaved:
        _records[chat] = record
        _save_soon()


def _path() -> Path:
    return config_dir() / CHAT_HARNESS_DIR / CHAT_HARNESS_FILE


def _save_soon() -> None:
    """Save off the event loop. After a failure the next change or landed turn tries again."""
    global _unsaved
    _unsaved = True
    try:
        asyncio.get_running_loop().run_in_executor(None, _save)
    except RuntimeError:
        _save()


def _save() -> None:
    global _unsaved
    with _save_lock:
        _unsaved = False
        try:
            path = _path()
            mkdirs_owner_only(path.parent)
            rows = {chat: record._asdict() for chat, record in dict(_records or {}).items()}
            body = json.dumps({"chats": rows})
            atomic_write(path, body, fsync=True, restrict_to_owner=True)
        except OSError:
            _unsaved = True
            logger.warning("Could not save which harness each chat runs on", exc_info=True)


def _read() -> dict[str, ChatHarness] | None:
    """The saved records, or ``None`` when there is no file this module wrote."""
    from kiro_crew.dashboard.pinned_session_order import read_store_file

    try:
        data = read_store_file(_path(), _MAX_FILE_BYTES)
        if data is None:
            return None
        rows = json.loads(data)["chats"]
        records = {chat: ChatHarness(row["harness"], row["follow"]) for chat, row in rows.items()}
        if not all(isinstance(field, str) for record in records.values() for field in record):
            raise TypeError("a record holds something other than text")
        return records
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        logger.warning("Could not read which harness each chat runs on", exc_info=True)
        return None


def load(session_map: SessionMap, log: ConversationLog) -> None:
    """Read the records, before any session starts. Blocking.

    The first start fills them from the saved chats, and so does one that finds the file
    damaged.
    """
    global _records
    _records = _read()
    if _records is not None:
        return
    labels = session_map.harness_labels()
    if labels is None:
        # An empty map would record nobody, and no later start would fill it again.
        logger.warning("The session map is unread; no chat stays on its harness until restart")
        return
    _records = _fill(labels, log)
    _save()


def _fill(labels: dict[str, str], log: ConversationLog) -> dict[str, ChatHarness]:
    """A record for every saved chat a harness has worked in."""
    known = {chat_of(key): _backend_of_label(label) for key, label in labels.items()}
    # A damaged map was set aside, and the one in its place lacks every chat from before.
    whole_map = not any(config_dir().glob(f"{SESSION_MAP_FILENAME}.corrupt-*"))
    kiro_ran_here = whole_map and backends.ACP_BACKEND_KAS in known.values()
    records: dict[str, ChatHarness] = {}
    unused_forks: list[tuple[float, str, str]] = []
    for stem, _mtime in log.newest_session_stems(sys.maxsize)[0]:
        chat = chat_of(stem)
        if chat in records or not _keeps_record(stem) or _decided_elsewhere(chat):
            continue
        saved = log.get_metadata(stem)
        if saved.get("app") or saved.get("backend"):
            continue
        created = str(saved.get("created_at") or "")
        harness, since = known.get(chat), ""
        if chat not in known and kiro_ran_here and not chat.startswith("cron_"):
            # The start-up clean-up drops only the entries of the removed Kiro CLI, so a
            # chat without one ran on it. Two kinds have none for another reason: a job's
            # session is not always mapped, and an imported chat ran on another computer,
            # which shows in answers that are all older than the chat.
            harness, since = backends.ACP_BACKEND_KAS, created
        if harness is not None and _a_harness_worked_in(log._path(stem), since):
            records[chat] = ChatHarness(harness)
        elif chat not in known and not _a_harness_worked_in(log._path(stem), created):
            parent = chat_of(str(saved.get("forked_from") or ""))
            unused_forks.append((_seconds(created), chat, parent))
    # All the text of a fork nobody has written in yet is its parent's. In the order they
    # were made, for a fork of a fork: closing a chat changes its file later.
    for _made, chat, parent in sorted(unused_forks):
        harness = records[parent].harness if parent in records else known.get(parent)
        if harness is not None:
            records[chat] = ChatHarness(harness)
    logger.info("Recorded the harness of %d saved chats", len(records))
    return records


def _backend_of_label(label: str) -> str | None:
    """The backend a session-map *label* names, or ``None`` for one this build does not know."""
    known: Iterable[Any] = backends.ACP_BACKENDS_KNOWN
    named = {provider_label_for_backend(backend): _runtime_id(backend) for backend in known}
    return named.get(label) if isinstance(label, str) else None


def _a_harness_worked_in(path: Path, since: str) -> bool:
    """Whether the transcript at *path* holds an answer or a tool call not older than *since*."""
    try:
        with open(path, encoding="utf-8", errors="replace") as lines:
            rows = (message_row(line) for line in lines)
            return any(
                row
                and row.get("role") in ("assistant", "tool")
                and (not since or _seconds(row.get("ts")) >= _seconds(since))
                for row in rows
            )
    except OSError:
        logger.warning("Could not read a saved chat to record its harness", exc_info=True)
        return False


def _seconds(stamp: object) -> float:
    """The time of *stamp*; an unreadable one is the oldest."""
    unreadable, seconds = transcript_sort_key(str(stamp or ""))
    return float("-inf") if unreadable else seconds
