"""``get_chat_session(query=...)`` searches the tool calls of one chat by word.

A chat that takes over from another often has only the old chat's key, and what a tool
printed there is in no replay and in no ``search_chat_history`` result.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from redaction_structured_cases import PEM_BEGIN, aws_key_id, github_classic

from kiro_crew import mcp_core
from kiro_crew.config import KiroCrewConfig
from kiro_crew.history import ConversationLog, TranscriptBusy
from kiro_crew.mcp_shared import DeferredTool, drive_deferred
from kiro_crew.mcp_tools.catalog.sessions import schemas
from kiro_crew.platform.bootstrap import build_default_context
from kiro_crew.platform.context import set_context
from kiro_crew.platform.defaults import DefaultCredentialPolicy
from kiro_crew.testing.synthetic_credentials import aws_secret
from kiro_crew.validation import GET_CHAT_SESSION_SCHEMA

KEY = "dashboard_chat-old"
TOKEN = github_classic(seed=11)
SECRET = aws_secret()
PRIVATE = {"memory_mode": "incognito"}
NOTHING = "No tool call of that conversation holds any of these words."


@pytest.fixture
def sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("KIROCREW_HOME", str(tmp_path))
    monkeypatch.setenv("KIROCREW_SESSION_KEY", "dashboard:global-v1")
    folder = tmp_path / "sessions"
    folder.mkdir()
    return folder


@pytest.fixture
def logged(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """The rows the tool writes to the audit log."""
    rows: list[dict] = []
    recorder = SimpleNamespace(log_tool_invocation=lambda **row: rows.append(row))
    monkeypatch.setattr(mcp_core, "sel", lambda: recorder)
    return rows


def _store(sessions: Path, *rows: dict, key: str = KEY, **metadata: str) -> None:
    """Write *rows* as the chat *key*, oldest first, as its file holds them."""
    lines = [{"_type": "metadata", "key": key, **metadata}]
    lines += [{**row, "ts": f"2026-12-01T10:{n:02d}:00+00:00"} for n, row in enumerate(rows)]
    text = "".join(json.dumps(line) + "\n" for line in lines)
    (sessions / f"{key}.jsonl").write_text(text, encoding="utf-8")


def _ran(call_id: object, output: str, title: str = "Run: a command", **meta: str) -> dict:
    meta = {"tool_call_id": call_id, "output": output, **meta}
    return {"role": "tool", "content": f"Tool: {title}", "meta": meta}


def _store_archived(sessions: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Store a chat that outgrew its file, so its first row, a tool call, is in the archive."""
    log = ConversationLog(base_dir=sessions)
    meta = {"tool_call_id": "call_1", "output": "walrus"}
    log.append(KEY, "tool", "Tool: Run: a command", extra_meta=meta)
    monkeypatch.setattr("kiro_crew.history._SESSION_MAX_BYTES", 400)
    monkeypatch.setattr("kiro_crew.history._SESSION_KEEP_LINES", 3)
    for n in range(20):
        log.append(KEY, "user", f"later row {n:02d}, long enough to rotate the file")


def _read(**args: object) -> str:
    return mcp_core._call_tool("get_chat_session", {"session_key": KEY, **args})


def _search(query: str) -> DeferredTool:
    """A search as the server's loop gets it, no step run yet."""
    return mcp_core._call_tool_deferrable("get_chat_session", {"session_key": KEY, "query": query})


def _calls(reply: str) -> list[str]:
    """The tool calls *reply* lists, in its order."""
    return re.findall(r"^\*\*Tool call\*\* `([^`]+)`", reply, re.MULTILINE)


class TestWhatItFinds:
    def test_a_word_only_a_tool_printed_leads_to_that_call(self, sessions):
        _store(
            sessions,
            {"role": "user", "content": "how fast is the link?"},
            _ran("call_1", "7 sizes, 3 passes\n32 MB  9.11 MB/s  ok"),
            {"role": "assistant", "content": "Fast enough for the night run."},
        )
        reply = _read(query="32 MB")
        assert (
            "**Tool call** `call_1` · 2026-12-01T10:01 UTC · Run: a command\n32 MB  9.11" in reply
        )
        assert "3 passes" not in reply and "3 passes" in _read(tool_call_id="call_1")

    def test_most_words_first_and_the_newest_among_equals(self, sessions):
        _store(
            sessions,
            _ran("call_both", "typical rate"),
            _ran("call_older", "typical day"),
            _ran("call_newer", "hourly rate"),
        )
        assert _calls(_read(query="typical rate")) == ["call_both", "call_newer", "call_older"]

    def test_a_call_with_only_the_common_words_is_counted_and_not_shown(self, sessions):
        others = [_ran(f"call_{n}", "in the list") for n in range(5)]
        _store(sessions, _ran("call_stall", "the longest stall: 4,281 ms"), *others)
        reply = _read(query="what was the longest stall in the list")
        assert _calls(reply) == ["call_stall"] and "not shown: 5." in reply

    def test_a_word_that_stands_alone_counts_more_than_a_part_of_one(self, sessions):
        _store(sessions, _ran("call_whole", "32 MB"), _ran("call_part", "1320 rows"))
        assert _calls(_read(query="32")) == ["call_whole", "call_part"]

    @pytest.mark.parametrize(
        "query", ["-Xmx2g", "#48213", '"walrus weight"', "(Weight)?", "->", "报告导出在哪里"]
    )
    def test_the_words_are_found_as_a_person_writes_them(self, sessions, query):
        output = "java -Xmx2g -> #48213: walrus weight, 导出报告失败"
        _store(sessions, _ran("call_1", output), _ran("call_2", "done"))
        assert _calls(_read(query=query)) == ["call_1"]

    def test_a_long_output_is_shown_by_its_best_lines_in_their_order(self, sessions):
        lines = [f"walrus {n}" for n in range(30)] + ["walrus weight 4711"]
        _store(sessions, _ran("call_1", "\n".join(lines)))
        shown = _read(query="walrus weight").splitlines()[-5:]
        assert shown == ["walrus 0", "walrus 1", "walrus 2", "walrus 3", "walrus weight 4711"]

    def test_a_long_line_is_shown_by_its_best_parts(self, sessions):
        filler = "a word, " * 200
        _store(sessions, _ran("call_1", f"{filler}walrus 4711, {filler}tusk 8150, {filler}"))
        reply = _read(query="walrus tusk")
        assert re.search(r"\n….*walrus 4711.*…\n….*tusk 8150.*…$", reply) and len(reply) < 1_000

    @pytest.mark.parametrize(
        ("line", "number"),
        [
            ("a " * 149 + "4,281 ms was the longest stall", "4,281"),
            (",".join(str(1_000 + 37 * n) for n in range(700)), "11730"),
        ],
        ids=["between words", "in a list without blanks"],
    )
    def test_a_long_line_is_not_cut_inside_a_number(self, sessions, line, number):
        _store(sessions, _ran("call_1", line))
        assert re.search(rf"\b{number}\b", _read(query=number))

    def test_a_long_reply_is_cut_and_says_so(self, sessions):
        _store(sessions, *(_ran(f"call_{n}", "walrus " * 200) for n in range(50)))
        reply = _read(query="walrus")
        shown = len(_calls(reply))
        assert shown and len(reply) < 9_000 and reply.endswith(f"not shown: {50 - shown}.")

    def test_an_answer_out_of_time_shows_the_best_call_and_counts_the_rest(
        self, sessions, monkeypatch
    ):
        outputs = {"call_1": "walrus", "call_best": "walrus tusk", "call_3": "tusk"}
        _store(sessions, *(_ran(call_id, output) for call_id, output in outputs.items()))
        monkeypatch.setattr("kiro_crew.mcp_tools.sessions._SEARCH_STEP_SECS", 0)
        reply = _read(query="walrus tusk")
        assert _calls(reply) == ["call_best"] and reply.endswith("not shown: 2.")

    def test_an_older_file_of_the_same_tab_is_searched(self, sessions):
        older = _ran("call_1", "walrus"), _ran("call_2", "walrus, replaced in the newer file")
        _store(sessions, *older, key="dashboard_chat-1", tab_id="tab-1")
        _store(sessions, _ran("call_2", "done"), tab_id="tab-1")
        assert _calls(_read(query="walrus")) == ["call_1"]

    def test_a_row_moved_to_the_archive_is_found(self, sessions, monkeypatch):
        _store_archived(sessions, monkeypatch)
        assert "walrus" not in (sessions / f"{KEY}.jsonl").read_text(encoding="utf-8")
        reply = _read(query="walrus")
        assert _calls(reply) == ["call_1"] and "not searched" not in reply

    @pytest.mark.parametrize(
        "harm",
        [Path.unlink, lambda segment: segment.write_text("{")],
        ids=["gone", "unreadable"],
    )
    @pytest.mark.parametrize(
        "beside",
        ["dashboard_chat-1", "dashboard_chat-z"],
        ids=["the tab's newest file", "an older file"],
    )
    def test_it_says_when_old_rows_were_not_searched(self, sessions, monkeypatch, harm, beside):
        _store_archived(sessions, monkeypatch)
        ConversationLog(base_dir=sessions).update_metadata(KEY, {"tab_id": "tab-1"})
        _store(sessions, _ran("call_2", "done"), key=beside, tab_id="tab-1")
        for segment in (sessions / "archive").glob("*.jsonl"):
            harm(segment)
        assert "older rows were not searched" in _read(query="walrus")

    def test_a_call_that_names_a_key_hides_no_other_call(self, sessions):
        named = _ran("call_2", f"docs/tls.md:12: a private key starts with {PEM_BEGIN}\nend")
        _store(sessions, _ran("call_1", "private registry"), named)
        assert _calls(_read(query="private")) == ["call_2", "call_1"]

    def test_a_long_search_lets_other_calls_go_first(self, sessions, monkeypatch):
        """Many can wait at once, so none keeps what it read."""
        _store(sessions, *(_ran(f"call_{n}", "walrus 4711") for n in range(3)))
        monkeypatch.setattr("kiro_crew.mcp_tools.sessions._SEARCH_STEP_SECS", 0)
        search = _search("walrus")
        for _ in range(3):
            assert search.step() is None and "4711" not in str(vars(search))
        assert search.step() == _read(query="walrus")


class TestWhatItNeverReaches:
    """It shows and confirms nothing that a ``tool_call_id`` read of the same chat hides."""

    def test_only_the_calls_and_the_text_that_read_returns(self, sessions):
        _store(
            sessions,
            _ran("call_1", "a" * 8_000 + " walrus"),
            _ran("call_2", "done", input='{"command": "feed the walrus"}'),
            _ran("call_3", "walrus, replaced by the next row"),
            _ran("call_3", "done"),
            *(_ran(unreadable, "walrus") for unreadable in ("", "call|4", "5" * 501, ["6"], {}, 7)),
            {"role": "tool", "content": "Tool: walrus"},
            {"role": "user", "content": "walrus", "meta": {"tool_call_id": "call_8"}},
            _ran("call_9", ""),
        )
        assert _read(query="walrus").startswith(NOTHING)
        for call_id, note in (("call_1", "more chars not shown"), ("call_9", "no output stored")):
            assert note in _read(tool_call_id=call_id)
            assert _read(query=note).startswith(NOTHING)

    def test_two_secrets_that_read_masks_alike_answer_every_search_alike(self, sessions):
        guesses = [TOKEN, TOKEN[8:20], f"key {TOKEN[8:20]}", "key", "redacted", "credential"]
        answers = []
        for token in (TOKEN, github_classic(seed=12)):
            calls = _ran("call_1", f"key {token}"), _ran("call_2", "key missing")
            _store(sessions, *calls, title=f"about {token}")
            answers.append([_read(query=guess) for guess in guesses])
        assert answers[0] == answers[1]
        assert answers[0][1].startswith(NOTHING) and TOKEN[8:20] not in "".join(answers[0])

    @pytest.mark.parametrize(
        ("title", "output"),
        [
            (f"Tool: cat <<EOF\ndatabase:\n  user: me\n  password: {SECRET}\nEOF", "done"),
            (f"Tool: aws iam create-access-key # {aws_key_id()}", SECRET),
            (f"refresh_token={SECRET}).then", "done"),
        ],
        ids=["the lines beside it", "the title over it", "the words that read adds"],
    )
    def test_a_secret_masked_by_what_is_around_it_stays_masked(self, sessions, title, output):
        _store(sessions, {**_ran("call_1", output), "content": title})
        assert SECRET[:12] not in _read(tool_call_id="call_1")
        reply = _read(query="cat aws then")
        assert _calls(reply) == ["call_1"] and SECRET[:12] not in reply
        assert _read(query=SECRET[:12]).startswith(NOTHING)

    def test_a_rule_an_edition_adds_is_kept(self, sessions):
        class Edition(DefaultCredentialPolicy):
            def redact(self, text: str) -> str:
                return super().redact(text).replace("tulip", "[HIDDEN]")

        context = build_default_context(KiroCrewConfig())
        set_context(dataclasses.replace(context, credentials=Edition()))
        _store(sessions, _ran("call_1", "badge code tulip"))
        assert "badge code [HIDDEN]" in _read(query="badge")
        assert _read(query="tulip").startswith(NOTHING)

    def test_a_private_chat_is_refused(self, sessions):
        _store(sessions, _ran("call_1", "walrus 4711"), memory_mode="incognito")
        reply = _read(query="walrus")
        assert "is private" in reply and "4711" not in reply

    def test_another_workspace_needs_the_opt_in_of_a_read(self, sessions):
        _store(sessions, _ran("call_1", "walrus 4711"), workspace="beta")
        refused = _read(query="walrus")
        assert "different workspace" in refused and "4711" not in refused
        assert "4711" in _read(query="walrus", all_workspaces=True)

    def test_another_crews_chat_is_refused(self, sessions):
        assert "query reads this gateway's transcripts only" in _read(query="walrus", crew="peer")

    @pytest.mark.parametrize(
        ("change", "told", "outcome"),
        [
            (lambda log: log.update_metadata(KEY, PRIVATE), "is private", "refused_incognito"),
            (lambda log: log.rewrite_session(KEY, []), NOTHING, "no_results"),
            (lambda log: log.delete_session(KEY), NOTHING, "no_results"),
        ],
        ids=["made private", "emptied", "deleted"],
    )
    def test_a_chat_that_changes_during_a_search_is_answered_as_it_is_then(
        self, sessions, monkeypatch, logged, change, told, outcome
    ):
        _store(sessions, *(_ran(f"call_{n}", "walrus 4711") for n in range(3)))
        monkeypatch.setattr("kiro_crew.mcp_tools.sessions._SEARCH_STEP_SECS", 0)
        search = _search("walrus")
        assert search.step() is None
        change(ConversationLog(base_dir=sessions))
        reply = drive_deferred(search)
        assert told in reply and "4711" not in reply
        assert [row["outcome"] for row in logged] == [outcome]

    def test_a_chat_that_is_being_written_is_asked_for_again(self, sessions, monkeypatch, logged):
        def busy(self, key):
            raise TranscriptBusy(key)

        _store(sessions, _ran("call_1", "walrus 4711"))
        monkeypatch.setattr(ConversationLog, "_withhold_if_restricted", busy)
        assert "try again in a moment" in _read(query="walrus")
        assert [row["outcome"] for row in logged] == ["busy"]


class TestItsArguments:
    def test_the_tool_offers_every_argument_it_takes(self):
        (tool,) = (tool for tool in schemas() if tool["name"] == "get_chat_session")
        takes = {field.name for field in GET_CHAT_SESSION_SCHEMA.fields}
        assert set(tool["inputSchema"]["properties"]) == takes and "query" in takes

    def test_one_call_is_read_or_the_chat_is_searched(self, sessions):
        _store(sessions, _ran("call_1", "walrus 4711"))
        reply = _read(tool_call_id="call_1", query="walrus")
        assert "cannot be combined with tool_call_id" in reply and "4711" not in reply

    def test_a_query_has_500_characters_at_most(self, sessions):
        _store(sessions, _ran("call_1", "walrus"))
        assert _calls(_read(query="walrus ".ljust(500, "x"))) == ["call_1"]
        assert "exceeds max length 500" in _read(query="walrus ".ljust(501, "x"))

    def test_a_blank_query_reads_the_messages(self, sessions):
        _store(sessions, {"role": "user", "content": "hello"}, _ran("call_1", "walrus"))
        assert _read(query="  ") == _read() and "hello" in _read()

    def test_the_log_holds_the_outcome_and_none_of_the_words(self, sessions, logged):
        _store(sessions, _ran("call_1", "walrus"))
        assert "walrus" in _search("walrus").step() and not logged  # a cancel can still drop it
        _read(query="walrus")
        _read(query="penguin")
        assert [(row["outcome"], row["metadata"]) for row in logged] == [
            ("success", {"query_len": 6, "result_count": 1}),
            ("no_results", {"query_len": 7, "result_count": 0}),
        ]
        assert "walrus" not in str(logged) and "penguin" not in str(logged)
