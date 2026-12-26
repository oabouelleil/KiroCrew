"""One record per chat says which harness gave its last answer; the first start fills them."""

from __future__ import annotations

import json
import os
import time
from unittest.mock import MagicMock

import pytest

from kiro_crew import chat_harness
from kiro_crew.agent_sdk import backends
from kiro_crew.channel_transcript_migration import migrate_channel_transcripts
from kiro_crew.config.paths import config_dir
from kiro_crew.history import ConversationLog
from kiro_crew.session_map import SessionMap

KAS, CLAUDE, CODEX = (
    backends.ACP_BACKEND_KAS,
    backends.ACP_BACKEND_CLAUDE,
    backends.ACP_BACKEND_CODEX,
)
SLOT = "chat-1-abc"
CHAT = f"dashboard:{SLOT}"
THREAD = "slack:1700000000.000100"
JOB = "cron:0a1b2c3d"


def _saved_chat(log: ConversationLog, key: str, *roles: str, created: float = 0, **meta) -> None:
    """A chat on disk whose rows were written at 1,000 seconds after the epoch."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(created))
    rows = [{"_type": "metadata", "created_at": stamp, **meta}]
    at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(1_000))
    rows += [{"role": role, "content": "some text", "ts": at} for role in roles]
    log._path(key).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _map(**entries: dict) -> None:
    (config_dir() / "session_map.json").write_text(json.dumps(entries), encoding="utf-8")


def _entry(provider: str, **fields) -> dict:
    return {"sid": f"{provider or 'none'}-sid", "provider": provider, **fields}


def _recorded() -> dict[str, str]:
    return {chat: record.harness for chat, record in (chat_harness._records or {}).items()}


@pytest.fixture
def log():
    log = ConversationLog()
    log.init()
    return log


def test_the_first_start_records_every_saved_chat_a_harness_worked_in(log):
    for name in ("claude", "kas", "acp", "bare", "left", "tools", "silent", "opened"):
        roles = {"tools": ("user", "tool"), "silent": ("user",), "opened": ()}
        _saved_chat(log, f"dashboard:{name}", *roles.get(name, ("user", "assistant")))
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _saved_chat(log, "dashboard:imported", "user", "assistant", created=2_000)
    _saved_chat(log, "dashboard:named", "user", "assistant", backend="codex")
    _saved_chat(log, "dashboard:of-an-app", "user", "assistant", app="some-app")
    _saved_chat(log, "dashboard:member-helper", "user", "assistant")
    _saved_chat(log, THREAD, "user", "assistant")
    _saved_chat(log, JOB, "user", "assistant")
    _saved_chat(log, "cron:ffffffff", "user", "assistant")
    _saved_chat(log, f"{JOB}:11223344", "user", "assistant")
    _saved_chat(log, "subagent:7", "user", "assistant")
    left = _entry("claude_code", replaced_by="codex-sid")
    _map(
        **{
            "dashboard:claude": _entry("claude_code"),
            "dashboard:kas": _entry("kas"),
            "dashboard:acp": _entry("acp"),
            "dashboard:bare": _entry(""),
            "dashboard:left": _entry("codex", unlanded_sid="codex-sid", left_session=left),
            "dashboard:tools": _entry("codex"),
            "dashboard:silent": _entry("codex"),
            "dashboard:opened": _entry("codex"),
            THREAD: _entry("codex"),
            JOB: _entry("claude_code"),
        }
    )

    chat_harness.load(SessionMap(), log)

    kiro = ("kas", "acp", "bare", "unmapped")
    assert _recorded() == {
        **dict.fromkeys(kiro, KAS),
        "claude": CLAUDE,
        "left": CLAUDE,
        "tools": CODEX,
        "slack_1700000000.000100": CODEX,
        "cron_0a1b2c3d": CLAUDE,
    }


def test_a_label_this_build_does_not_know_is_not_taken_for_kiro(log):
    for name in ("kiro", "newer", "broken"):
        _saved_chat(log, f"dashboard:{name}", "user", "assistant")
    broken = {"sid": "a", "provider": ["kas"]}
    _map(
        **{
            "dashboard:kiro": _entry("kas"),
            "dashboard:newer": _entry("a_newer_harness"),
            "dashboard:broken": broken,
        }
    )

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {"kiro": KAS}


def test_a_fork_nobody_has_written_in_yet_takes_its_parents_harness(log):
    _saved_chat(log, CHAT, "user", "assistant")
    _saved_chat(log, "dashboard:kiro", "user", "assistant")
    _saved_chat(log, "dashboard:unused", "user", "assistant", created=2_000, forked_from=CHAT)
    _saved_chat(log, "dashboard:used", "user", "assistant", forked_from=CHAT)
    _saved_chat(log, "dashboard:far", "user", "assistant", created=2_000, forked_from="dashboard:x")
    # Its parent's session was the removed Kiro CLI's, which the map does not hold.
    _saved_chat(
        log, "dashboard:older", "user", "assistant", created=2_000, forked_from="dashboard:used"
    )
    _map(**{CHAT: _entry("claude_code"), "dashboard:kiro": _entry("kas")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {
        SLOT: CLAUDE,
        "kiro": KAS,
        "unused": CLAUDE,
        "used": KAS,
        "older": KAS,
    }


def test_only_an_unused_fork_takes_its_parents_harness_also_from_another_fork(log):
    _saved_chat(log, CHAT, "user", "assistant")
    _saved_chat(log, "dashboard:first", "user", "assistant", created=2_000, forked_from=CHAT)
    _saved_chat(
        log, "dashboard:second", "user", "assistant", created=3_000, forked_from="dashboard:first"
    )
    # Closed after the second one was made.
    os.utime(log._path("dashboard:first"), (2**31, 2**31))
    # Its last answer is its own, from a harness the map does not name.
    _saved_chat(log, "dashboard:used", "user", "assistant", forked_from=CHAT)
    _map(**{CHAT: _entry("claude_code")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: CLAUDE, "first": CLAUDE, "second": CLAUDE}


@pytest.mark.parametrize("key", [THREAD, JOB], ids=["chat-app-thread", "job"])
def test_folding_an_old_copy_into_its_chat_keeps_the_record(log, key):
    """Every gateway start folds such copies in, after it has read the records."""
    link = {"linked_session_key": key} if key == JOB else {}
    copy = f"dashboard:{chat_harness.chat_of(key)}"
    _saved_chat(log, key, "user", "assistant", **link)
    _saved_chat(log, copy, "user", "assistant", "user", "assistant", closed=True)
    _map(**{key: _entry("kas")})
    chat_harness.load(SessionMap(), log)

    assert migrate_channel_transcripts(log) == 1

    assert log._path(key).exists() and chat_harness.stays_on(key, CLAUDE) == KAS


def test_a_chat_with_no_entry_is_not_guessed_where_kiro_never_ran(log):
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _map(**{"dashboard:other": _entry("claude_code")})

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {}


def test_an_unread_map_writes_no_file_and_the_next_start_fills_it(log, caplog):
    _saved_chat(log, CHAT, "user", "assistant")
    _map(**{CHAT: _entry("claude_code")})
    unread = SessionMap()
    unread._load_failed = True

    chat_harness.load(unread, log)

    assert not chat_harness._path().exists()
    assert "stays on its harness" in caplog.text
    chat_harness.note_answer(CHAT, KAS, KAS)
    assert not chat_harness._path().exists()
    chat_harness.load(SessionMap(), log)
    assert _recorded() == {SLOT: CLAUDE}


def test_a_map_that_did_not_parse_writes_no_file(log):
    _saved_chat(log, CHAT, "user", "assistant")
    (config_dir() / "session_map.json").write_text("{", encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert not chat_harness._path().exists()


def test_nothing_is_guessed_once_a_damaged_map_was_set_aside(log):
    _saved_chat(log, "dashboard:unmapped", "user", "assistant")
    _saved_chat(log, CHAT, "user", "assistant")
    _map(**{CHAT: _entry("kas")})
    (config_dir() / "session_map.json.corrupt-20261226T000000Z").write_text("{", encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: KAS}


def test_after_the_first_start_a_record_alone_decides(log):
    _map(**{CHAT: _entry("kas")})
    _saved_chat(log, CHAT, "user", "assistant")
    chat_harness.load(SessionMap(), log)
    _map(**{CHAT: _entry("codex"), "dashboard:later": _entry("codex")})
    _saved_chat(log, "dashboard:later", "user", "assistant")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: KAS}
    saved = json.loads(chat_harness._path().read_text(encoding="utf-8"))
    assert saved == {"chats": {SLOT: {"harness": KAS, "follow": ""}}}


@pytest.mark.parametrize(
    "damage",
    [
        "",
        "[]",
        "{",
        "{}",
        '{"chats": {"chat-1-abc": {"harness": "kas"}}}',
        '{"chats": {"chat-1-abc": {"harness": ["kas"], "follow": ""}}}',
    ],
)
def test_a_damaged_file_is_filled_again(log, damage):
    _map(**{CHAT: _entry("claude_code")})
    _saved_chat(log, CHAT, "user", "assistant")
    path = chat_harness._path()
    path.parent.mkdir()
    path.write_text(damage, encoding="utf-8")

    chat_harness.load(SessionMap(), log)

    assert _recorded() == {SLOT: CLAUDE}


def test_a_failed_save_still_counts_and_the_next_finished_turn_tries_again(log, monkeypatch):
    chat_harness.load(SessionMap(), log)
    monkeypatch.setattr(chat_harness, "atomic_write", MagicMock(side_effect=OSError("disk full")))
    chat_harness.note_answer(CHAT, KAS, KAS)
    assert chat_harness.stays_on(CHAT, CLAUDE) == KAS
    monkeypatch.undo()

    chat_harness.note_answer(CHAT, KAS, KAS)

    assert SLOT in json.loads(chat_harness._path().read_text(encoding="utf-8"))["chats"]


def test_a_side_chat_runs_where_its_chat_does(log):
    chat_harness.load(SessionMap(), log)
    chat_harness.note_answer(CHAT, KAS, KAS)
    side = f"side:{SLOT}:2"
    assert chat_harness.stays_on(side, CLAUDE) == KAS
    # Its own answers say nothing about the chat.
    chat_harness.note_answer(side, CLAUDE, CLAUDE)
    assert _recorded() == {SLOT: KAS}
