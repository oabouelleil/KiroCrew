"""Count the real stops at a plan limit or a busy service.

Each stop writes one line to ``<data home>/logs/limit_stops.jsonl`` and one more when it
is over; a random ``id`` joins the two. A stop is an error that ended or parked the work:
a chat's error card, a job's failed run, a sub-agent's wait or failure. The quick tries
before it are not counted, nor is a model the provider refused or a harness that is slow
to start.

- The file holds no text, name, key, account or path. ``limit_stops_open.json`` beside it
  ties each ``id`` still open to a digest of its key, so a stop open at a restart still
  finds its end. A temporary chat's tie stays in memory.
- It is never sent, and nothing in Kiro Crew acts on it.
- The work only puts a step on a queue; one thread owns both files. A slow or failed
  write therefore never reaches a turn.
- What is not known is ``"unknown"``.

``try`` names the start that followed the stop: for a chat, the ``via`` its caller gave
``continue_slot_turn``. A new automatic try is counted by passing a ``via`` of its own.
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import queue
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

from kiro_crew.atomic_write import atomic_write
from kiro_crew.autonudge_stop_log import append_record, stops_path
from kiro_crew.config import config_dir
from kiro_crew.jsonl_util import bounded_records

logger = logging.getLogger(__name__)

STOPS_FILE = "limit_stops.jsonl"
OPEN_FILE = "limit_stops_open.json"
UNKNOWN = "unknown"
#: A stop nothing followed for this long is over (``nothing_7_days``).
GIVE_UP_SECS = 7 * 86400.0

#: Queue-entry meta key naming what continued the chat (:func:`via_meta`).
VIA_META_KEY = "continueVia"
#: The ``via`` values of a button; every other one is automatic. A plain Resume passes none.
_BUTTONS = frozenset({"resume", "resume_all", "repair_images", "code_channel_resume"})
#: The passing faults that ``AcpError`` reads from the service's own answer. Others pass
#: too (``acp_error_is_transient``), such as a slow start, but come from this computer.
_SERVICE_FAULTS = ("throttle", "server_error", "connection_failure", "model_unavailable")


class _Event(NamedTuple):
    """What started the stopped work again, or ended it."""

    how: str
    at: float
    you_wrote: int | str = UNKNOWN
    tried: str = "none"
    harness: str = UNKNOWN


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _lines(path: Path) -> Iterator[dict[str, Any]]:
    try:
        with open(path, "rb") as fh:
            for line in bounded_records(fh, path, label="limit stops"):
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                    yield entry
    except OSError:
        return


class _Book:
    """The stops still open in one data home. Only the writer thread touches it."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.ties_path = stops_path(base, OPEN_FILE)
        #: By key digest; a stop whose tie is lost sits under its own id, where only
        #: the 7 days find it.
        self.open: dict[str, dict[str, Any]] = {}
        #: Lines a failed write left, oldest first: they go out before the next one.
        self.unwritten: list[dict[str, Any]] = []
        try:
            ties = dict(json.loads(self.ties_path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            ties = {}
        path = stops_path(base, STOPS_FILE)
        for entry in (*_lines(path.with_name(path.name + ".1")), *_lines(path)):
            key = str(ties.get(entry["id"], entry["id"]))
            if "over_at" in entry:
                self.open.pop(key, None)
                continue
            try:
                at = datetime.fromisoformat(entry["stopped_at"]).timestamp()
            except (KeyError, TypeError, ValueError):
                continue
            self._hold(key, entry, at, kept=key != entry["id"])

    def _hold(self, key: str, line: dict[str, Any], at: float, kept: bool) -> None:
        #: ``start`` is the event that started the work again, while its result is open.
        self.open[key] = {"line": line, "at": at, "kept": kept, "start": None}

    def _write(self, line: dict[str, Any]) -> None:
        self.unwritten.append(line)
        while self.unwritten and append_record(self.base, self.unwritten[0], STOPS_FILE):
            del self.unwritten[0]
        ties = {stop["line"]["id"]: key for key, stop in self.open.items() if stop["kept"]}
        try:
            atomic_write(self.ties_path, json.dumps(ties), mode=0o600)
        except Exception:
            logger.warning("limit stop counter: the open stops were not saved", exc_info=True)

    def give_up_old(self) -> None:
        now = time.time()
        for key, stop in list(self.open.items()):
            if now - stop["at"] >= GIVE_UP_SECS:
                self.end(key, _Event("nothing_7_days", stop["at"] + GIVE_UP_SECS))

    def begin(self, key: str, line: dict[str, Any], at: float, kept: bool) -> None:
        line = {"id": secrets.token_hex(8), "stopped_at": _iso(at), **line}
        self._hold(key, line, at, kept)
        self._write(line)

    def end(self, key: str, event: _Event) -> None:
        line = self.open.pop(key)["line"]
        moved = UNKNOWN not in (line.get("harness"), event.harness)
        moved = moved and line.get("harness") != event.harness
        self._write(
            {
                "id": line["id"],
                "over_at": _iso(event.at),
                "how": "moved" if moved else event.how,
                "try": event.tried,
                "you_wrote_min_ago_then": event.you_wrote,
            }
        )


# Steps, run on the writer thread. *now* is the moment a step reports.


def _tried(stop: dict[str, Any]) -> str:
    return stop["start"].tried if stop["start"] else "none"


def _stop(book: _Book, key: str, line: dict[str, Any], now: _Event, final: str) -> None:
    """A job or a sub-agent stopped; *final* says how, when it is over at once."""
    stop, tried = book.open.get(key), now.tried
    # Its run's end reports the same stop again: nothing started it since, or it is the
    # one busy spell the run waited on several times.
    same = stop is not None and (
        stop["start"] is None or stop["line"].get("cause") == line["cause"] == "busy"
    )
    if stop is not None:
        tried = _tried(stop) if stop["start"] else tried
    if not (final and same):
        if stop is not None:
            book.end(key, now._replace(how="stopped_again", tried=tried))
        book.begin(key, line, now.at, kept=True)
        tried = "none"
    if final:
        book.end(key, now._replace(how=final, tried=tried))


def _start(book: _Book, key: str, event: _Event) -> None:
    """The stopped work was started again; how that ends is not known yet."""
    if (stop := book.open.get(key)) is not None:
        stop["start"] = event


def _went_on(book: _Book, key: str, event: _Event) -> None:
    """The stopped work went on, with the start it was given before or with *event*."""
    if (stop := book.open.get(key)) is not None and event.at >= stop["at"]:
        book.end(key, stop["start"] or event)


def _cut(book: _Book, key: str, now: _Event) -> None:
    """The stopped work ended without going on."""
    if (stop := book.open.get(key)) is not None:
        book.end(key, now._replace(tried=_tried(stop)))


def _turn(
    book: _Book,
    key: str,
    start: _Event,
    now: _Event,
    state: str,
    line: dict[str, Any] | None,
    kept: bool,
) -> None:
    """A chat turn ended: *state* is ``answered``, ``trying``, ``cancelled`` or empty."""
    stop = book.open.get(key)
    if stop is not None and start.at >= stop["at"]:
        # A quick try goes on with the start before it.
        began: _Event = stop["start"] or start
        start = began._replace(harness=start.harness)
        stop["start"] = start if state == "trying" else None
        if state == "answered":
            book.end(key, start)
        elif state == "cancelled":
            book.end(key, now._replace(how="cancelled", tried=start.tried))
    if line is not None:
        if key in book.open:
            book.end(key, now._replace(how="stopped_again", tried=start.tried))
        book.begin(key, line, now.at, kept)


_steps: queue.SimpleQueue[tuple[Path, Callable[..., None], tuple[Any, ...]]] = queue.SimpleQueue()
_writer: threading.Thread | None = None  # process-cache-ok: one thread, a new book per data home
_writer_lock = threading.Lock()


def _write_steps() -> None:
    book: _Book | None = None
    while True:
        base, step, args = _steps.get()
        try:
            if book is None or book.base != base:
                book = _Book(base)
            book.give_up_old()
            step(book, *args)
        except Exception:
            logger.warning("limit stop counter: a step failed", exc_info=True)


def _post(step: Callable[..., None], *args: Any) -> None:
    global _writer
    _steps.put((config_dir(), step, args))
    with _writer_lock:
        if _writer is None:
            writer = threading.Thread(target=_write_steps, name="limit-stop-log", daemon=True)
            writer.start()  # raises when no thread is left: the next step tries again
            _writer = writer


def _never_raises(report: Callable[..., None]) -> Callable[..., None]:
    @functools.wraps(report)
    def guarded(*args: Any, **kwargs: Any) -> None:
        try:
            report(*args, **kwargs)
        except Exception:
            logger.warning("limit stop counter: %s failed", report.__name__, exc_info=True)

    return guarded


# What the lines say, read where the work runs.


def _key(kind: str, name: object) -> str:
    return hashlib.sha256(f"{kind}:{name}".encode()).hexdigest()[:16]


def _now(sessions: Any, how: str = "", tried: str = "none", at: float | None = None) -> _Event:
    """An event now, or at *at*, with the minutes since a person last typed into any chat."""
    from kiro_crew.quiescence import since_user_input

    since = since_user_input(sessions)
    minutes = UNKNOWN if since is None else int(since // 60)
    return _Event(how, time.time() if at is None else at, minutes, tried)


def _harness(client: Any, exc: BaseException | None = None) -> str:
    from kiro_crew.metrics.harness import harness_for_backend, harness_of

    found = harness_of(client)
    if found == UNKNOWN:
        found = harness_for_backend(getattr(exc, "usage_limit_backend", None))
    return found


def _line(
    what: str, sent_by: str, exc: BaseException, client: Any, now: _Event, refused_model: bool
) -> dict[str, Any] | None:
    """The first line for *exc*, or ``None`` when it is no limit and no busy service."""
    from kiro_crew.usage_limit_pause import limit_reset_at

    limit = getattr(exc, "usage_limit", False) is True
    busy = any(getattr(exc, fault, None) is True for fault in _SERVICE_FAULTS)
    if not limit and (refused_model or not busy):
        return None
    reset_at = limit_reset_at(exc)
    return {
        "harness": _harness(client, exc),
        "cause": "limit" if limit else "busy",
        "resets_in_min": UNKNOWN if reset_at is None else round((reset_at - now.at) / 60),
        "what": what,
        "sent_by": sent_by,
        "you_wrote_min_ago": now.you_wrote,
        "waiting": UNKNOWN,
    }


def _refused_model(exc: BaseException) -> bool:
    return getattr(exc, "model_unavailable", False) is True


# Chats.


def via_meta(via: str, person: bool) -> dict[str, list[str]]:
    """Queue-entry meta for ``continue_slot_turn``: how the chat goes on, and by which try."""
    tried = via or "resume"
    return {VIA_META_KEY: ["you_resumed" if person and tried in _BUTTONS else "by_itself", tried]}


@_never_raises
def turn_begins(turn: Any) -> None:
    turn.limit_stop = {"start": _now(turn.sessions), "line": None}


@_never_raises
def turn_refused(turn: Any, exc: BaseException, kind: object) -> None:
    """The turn ends on the error row for *exc*, of row kind *kind*: keep why."""
    from kiro_crew.dashboard.chat_utils import MODEL_UNAVAILABLE_KIND

    client = vars(turn).get("client")  # not bound when no session started
    refused_model = kind == MODEL_UNAVAILABLE_KIND
    turn.limit_stop["line"] = _line(
        "chat", UNKNOWN, exc, client, _now(turn.sessions), refused_model
    )


@_never_raises
def turn_ended(turn: Any, *, owed: bool) -> None:
    """Every chat turn's end; not *owed* when the person stopped the turn or closed the chat."""
    slot = turn.slot
    sent_by = _sent_by(turn)
    metas = [entry.get("meta") or {} for entry in turn._queued_entries]
    how, tried = next(
        (meta[VIA_META_KEY] for meta in metas if VIA_META_KEY in meta),
        ("you_wrote" if sent_by == "you" else "by_itself", "none"),
    )
    if _answered(turn):
        state = "answered"
    elif not owed:
        state = "cancelled"
    else:
        state = "trying" if turn._queued_own_recovery else ""
    line = turn.limit_stop["line"] if owed else None
    if line is not None:
        by_others = getattr(slot, "_created_by", "") or getattr(slot, "_app", "")
        line["what"] = "agent_chat" if by_others else "chat"
        line["sent_by"] = sent_by
        line["waiting"] = _waiting(turn)
    harness = _harness(vars(turn).get("client"))
    start = turn.limit_stop["start"]._replace(how=how, tried=tried, harness=harness)
    kept = getattr(slot, "memory_mode", "") != "temporary"
    _post(_turn, _key("chat", slot.key), start, _now(turn.sessions), state, line, kept)


@_never_raises
def chat_closed(sessions: Any, slot_key: str) -> None:
    _post(_cut, _key("chat", slot_key), _now(sessions, "cancelled"))


def _answered(turn: Any) -> bool:
    """Whether the model did anything in *turn*.

    Claude Code sends its own refusal as one piece of text just before the error, so in a
    turn that did not end properly one piece of text says nothing.
    """
    seen = vars(turn)
    worked = bool(turn._turn_thought or seen.get("_turn_tool_calls"))
    if seen.get("is_slash"):  # a harness can answer /usage without asking the model
        return worked
    if seen.get("_turn_stats_captured") and turn._turn_emitted:
        return True
    return worked or turn.limit_stop_texts > 1


def _sent_by(turn: Any) -> str:
    """Who sent the work of *turn*; for a recovery, who sent what it goes on with."""
    from kiro_crew.dashboard import chat_utils_injected_rows as rows
    from kiro_crew.dashboard.chat_delivery import TURN_ACTOR_META_KEY
    from kiro_crew.history_schema import HUMAN_TURN_META_KEY
    from kiro_crew.metrics import usage_attrs as attrs

    senders = {
        attrs.TRIGGER_USER: "you",
        attrs.TRIGGER_AGENT: "agent",
        attrs.TRIGGER_APP: "program",
        attrs.TRIGGER_WEBHOOK: "program",
        attrs.TRIGGER_SUBAGENT: "subagent_result",
        attrs.TRIGGER_SYSTEM: "note",
        attrs.TRIGGER_MONITOR: "loop",
        attrs.TRIGGER_CRON: "job",
    }
    kinds = {entry.get("kind") for entry in turn._queued_entries}
    if kinds & {rows.AUTOMATION_NOTICE_KIND, rows.SUBAGENT_HEALTH_PROMPT_KIND}:
        return "note"  # their turn actor reads as a loop's
    recovery = kinds & {rows.SYNTHETIC_RECOVERY_KIND, rows.FALSE_TOOL_BLOCKER_REPLAY_KIND}
    if not recovery and (sender := senders.get(attrs.current_trigger() or "")):
        return sender
    injected = {
        "cron": "job",
        "synthesis": "subagent_result",
        "mcp_app": "program",
        "resource": "program",
        "webhook": "program",
    }
    for row in reversed(turn.slot.messages):
        role, meta = row.get("role"), row.get("meta") or {}
        if role in ("nudge", "subagent"):
            return "loop" if role == "nudge" else "subagent_result"
        kind = meta.get("injectKind") or ""
        if role == "inject" and kind not in ("", "recovery", "user_replay"):
            return injected.get(kind, "note")
        if role == "user" and not meta.get("steer"):
            if meta.get(HUMAN_TURN_META_KEY) is True:
                return "you"
            if meta.get("relay"):
                return "agent"
            actor = attrs.trigger_from_turn_actor(meta.get(TURN_ACTOR_META_KEY), person_send=False)
            return senders.get(actor, UNKNOWN)
    return UNKNOWN


def _waiting(turn: Any) -> dict[str, int | str]:
    """How much of each kind waits with the chat."""
    from kiro_crew import autonudge
    from kiro_crew.agent_sdk.background_tasks import provider_running_jobs
    from kiro_crew.dashboard.terminal_run_wake import _runs

    def loops() -> int | str:
        if (service := autonudge.get_instance()) is None:
            return UNKNOWN
        loop = service.get_by_slot(slot.key)
        return int(loop is not None and loop.active)

    state, slot = turn.state, turn.slot
    counts: dict[str, Callable[[], int | str]] = {
        "messages": lambda: slot.queue_depth,
        "loops": loops,
        "subagents": lambda: len(state.subagents.running_agents_for(turn.session_key)),
        "commands": lambda: len(_runs(state, slot)) + provider_running_jobs(turn.client),
    }
    found: dict[str, int | str] = {}
    for name, count in counts.items():
        try:
            found[name] = count()
        except Exception:
            found[name] = UNKNOWN
    return found


# Sub-agents.


def _new_output(info: Any) -> bool:
    """Whether the run wrote text or ran a tool since the last time this was asked. One
    piece of text can be the refusal itself (:func:`_answered`)."""
    texts, turns, tools = info._limit_stop_output
    now = info._limit_stop_output = (info._limit_stop_texts, info.turns, info.tool_count)
    return now[0] > texts + 1 or now[1] > turns or now[2] > tools


def _started_by(info: Any) -> str:
    """Who started the run. A person can too, with a chat app's ``spawn`` command, and that
    leaves no mark; an agent's own start does, unless Kiro Crew was restarted since."""
    if info._spawned_under or info.depth > 1:
        return "agent"
    return "program" if info.app and not info.parent_session_key else UNKNOWN


def _ended_as(info: Any) -> str:
    # Its parent chat's end sets ``user_stopped`` too.
    return "cancelled" if info.user_stopped else "gave_up"


@_never_raises
def subagent_refused(manager: Any, info: Any, exc: BaseException, final: bool = False) -> None:
    """The run waits for *exc* to pass, or with *final* ends on it.

    A busy service counts once the run has waited as often in a row as a chat tries
    quickly (``TRANSIENT_RETRIES``), and its later waits are that same stop.
    """
    from kiro_crew.llm_helpers import TRANSIENT_RETRIES

    key, now = _key("subagent", info.id), _now(manager._sessions)
    if _new_output(info):
        info._limit_stop_waits = 0
        _post(_went_on, key, now._replace(how="by_itself"))
    info._limit_stop_waits += 1
    client = info._shared_provider
    if not info._session_sharing:
        client = manager._sessions.get_provider(info.conversation_key or f"subagent:{info.id}")
    line = _line("subagent", _started_by(info), exc, client, now, _refused_model(exc))
    waits_again = info._limit_stop_waits != TRANSIENT_RETRIES + 1 and not final
    if line is None or (line["cause"] == "busy" and waits_again):
        return
    _post(_stop, key, line, now, _ended_as(info) if final else "")


@_never_raises
def subagent_starts_again(manager: Any, info: Any, tried: str, how: str = "by_itself") -> None:
    _post(_start, _key("subagent", info.id), _now(manager._sessions, how, tried))


@_never_raises
def subagent_ended(manager: Any, info: Any) -> None:
    sessions = manager._sessions
    shutdown = manager._shutting_down or getattr(sessions, "final_drain_started", False) is True
    if info._ending_claimed or _new_output(info):
        _post(_went_on, _key("subagent", info.id), _now(sessions, "by_itself"))
    elif not (info._recovering or shutdown):  # else it may still go on, after a restart too
        _post(_cut, _key("subagent", info.id), _now(sessions, _ended_as(info)))


# Scheduled jobs. Only the gateway counts: a CLI process has no *sessions*.


@_never_raises
def job_refused(gateway: Any, job: Any, exc: BaseException, session_key: str) -> None:
    """A job's run failed on *exc*. A one-shot never runs again, so its stop is over at once."""
    scheduled = gateway.cron_svc.run_trigger(job.id) == "scheduled"
    now = _now(gateway.sessions, tried="next_run" if scheduled else "none")
    client = gateway.sessions.get_provider(session_key)
    line = _line("job", "job", exc, client, now, _refused_model(exc))
    if line is not None:
        one_shot = job.schedule.kind == "at" or job.delete_after_run
        _post(_stop, _key("job", job.id), line, now, "gave_up" if one_shot else "")


@_never_raises
def job_ran(sessions: Any, job_id: str, started_at: float, trigger: str) -> None:
    """A run of the job that started at *started_at* succeeded."""
    if sessions is not None:
        event = ("by_itself", "next_run") if trigger == "scheduled" else ("run_by_hand", "none")
        _post(_went_on, _key("job", job_id), _now(sessions, *event, at=started_at))


@_never_raises
def jobs_removed(sessions: Any, job_ids: Iterable[str]) -> None:
    if sessions is not None:
        for job_id in job_ids:
            _post(_cut, _key("job", job_id), _now(sessions, "cancelled"))
