"""``kirocrew update`` in a checkout with a ``.jj`` folder: whose commands it prints.

Someone who tried jj and went back to git still has that folder, so the update reads
from git's log of HEAD who moved it last. Real git runs here against a local origin
that is ahead. No jj is needed: ``_JJ_MOVE`` leaves HEAD and its log the way jj does.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from kiro_crew import cli_server
from kiro_crew.testing.wait import FALLBACK_TIMEOUT_SECS

_JJ_MOVE = ("update-ref", "--no-deref", "-m", "export from jj", "HEAD", "HEAD")
_GIT_COMMANDS = "  and run there:\n      git stash\n      kirocrew update\n      git stash pop\n"
_JJ_COMMANDS = (
    "  and run there:\n"
    "      jj bookmark create before-update\n"
    "      jj new @-\n"
    "      kirocrew update\n"
    "      jj rebase -s before-update -d @-\n"
    "      jj edit before-update\n"
    "      jj bookmark delete before-update\n"
)
_JJ_REBASE = "jj rebase -d main@origin"


def _git(cwd: Path, *args: str, check: bool = True) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        check=check,
        timeout=FALLBACK_TIMEOUT_SECS,
    ).stdout.strip()


def _release(origin: Path, name: str) -> None:
    (origin / "a.txt").write_text(f"{name}\n", encoding="utf-8")
    _git(origin, "add", "a.txt")
    _git(origin, "commit", "-q", "-m", name)
    _git(origin, "tag", name)


@pytest.fixture
def checkout(monkeypatch, tmp_path: Path) -> Path:
    """A clone on ``v2`` of an origin that has ``v3``, with a ``.jj`` and a ``jj`` to run."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _release(origin, "v1")
    _release(origin, "v2")
    proj = tmp_path / "proj"
    _git(tmp_path, "clone", "-q", str(origin), str(proj))
    _release(origin, "v3")
    (proj / ".jj" / "repo").mkdir(parents=True)
    monkeypatch.setenv("KIROCREW_PROJECT_DIR", str(proj))
    monkeypatch.setattr(
        "kiro_crew.platform.update_capability.running_from_checkout", lambda root, **kw: True
    )
    monkeypatch.setattr(
        "kiro_crew.platform.update_governance.update_blocked_reason", lambda url: ""
    )
    monkeypatch.setattr(cli_server.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    return proj


def _edit(proj: Path) -> None:
    (proj / "a.txt").write_text("mine\n", encoding="utf-8")


def _update_output(capsys) -> str:
    with pytest.raises(SystemExit):
        cli_server._update()
    return capsys.readouterr().out


def test_edits_get_jj_commands_where_jj_moved_head_last(checkout, capsys) -> None:
    _git(checkout, *_JJ_MOVE)
    _edit(checkout)
    out = _update_output(capsys)
    assert f"go to the checkout:\n      {checkout}\n{_JJ_COMMANDS}" in out
    assert "git stash" not in out


def test_edits_get_jj_commands_after_an_earlier_update_reset_head(checkout, capsys) -> None:
    _git(checkout, *_JJ_MOVE)
    _git(checkout, "reset", "-q", "--hard", _git(checkout, "rev-parse", "v1"))
    _edit(checkout)
    assert _JJ_COMMANDS in _update_output(capsys)


def test_edits_get_jj_commands_with_a_file_named_head(checkout, capsys) -> None:
    _git(checkout, *_JJ_MOVE)
    (checkout / "HEAD").write_text("mine\n", encoding="utf-8")
    _edit(checkout)
    assert _JJ_COMMANDS in _update_output(capsys)


@pytest.mark.parametrize(
    ("where", "commands"),
    [("--detach", _JJ_COMMANDS), ("main", _GIT_COMMANDS)],
    ids=["on-no-branch", "git-to-a-branch"],
)
def test_edits_where_jj_made_a_git_folder_without_a_log(checkout, capsys, where, commands) -> None:
    """``jj git colocation enable`` leaves git's log switched off."""
    _git(checkout, "checkout", "-q", where)
    _git(checkout, "config", "core.logAllRefUpdates", "false")
    shutil.rmtree(checkout / ".git" / "logs")
    _edit(checkout)
    assert commands in _update_output(capsys)


@pytest.mark.parametrize(
    ("first_is_there", "commands"),
    [(True, _JJ_COMMANDS), (False, _GIT_COMMANDS)],
    ids=["in-use", "first-one-deleted"],
)
def test_edits_in_a_second_jj_workspace(checkout, capsys, first_is_there, commands) -> None:
    repo = checkout / ".jj" / "repo"
    repo.rmdir()
    repo.write_text("../../first/.jj/repo", encoding="utf-8")
    if first_is_there:
        (checkout.parent / "first" / ".jj" / "repo").mkdir(parents=True)
    _git(checkout, *_JJ_MOVE)
    _edit(checkout)
    assert commands in _update_output(capsys)


@pytest.mark.parametrize(
    "moves",
    [
        [],
        [_JJ_MOVE, ("checkout", "-q", "main")],
        [_JJ_MOVE, ("checkout", "-q", "v1")],
        [_JJ_MOVE, ("reset", "-q", "--hard", "v1")],
        [_JJ_MOVE, ("reflog", "expire", "--expire=now", "--all")],
    ],
    ids=["jj-never-moved-head", "git-to-a-branch", "git-to-a-tag", "git-reset", "expired-log"],
)
def test_edits_keep_git_commands_where_a_jj_folder_was_left_behind(checkout, capsys, moves) -> None:
    for move in moves:
        _git(checkout, *move)
    _edit(checkout)
    out = _update_output(capsys)
    assert _GIT_COMMANDS in out
    assert " jj " not in out


@pytest.mark.parametrize(
    "steps",
    [
        [("merge", "mine")],
        [("cherry-pick", "mine")],
        [("revert", "--no-commit", "HEAD")],
        [("bisect", "start")],
        [("rebase", "main", "mine")],
        [("rebase", "--apply", "main", "mine")],
        [
            ("config", "core.logAllRefUpdates", "false"),
            ("reflog", "expire", "--expire=all", "--all"),
            ("rebase", "main", "mine"),
        ],
    ],
    ids=[
        "merge",
        "cherry-pick",
        "revert",
        "bisect",
        "rebase",
        "rebase-apply",
        "rebase-without-a-log",
    ],
)
def test_edits_keep_git_commands_in_an_unfinished_git_operation(checkout, capsys, steps) -> None:
    """jj's commands would delete it. HEAD is still where jj put it, so its log does not show it."""
    _git(checkout, "checkout", "-q", "-b", "mine", "v1")
    _edit(checkout)
    _git(checkout, "commit", "-q", "-a", "-m", "mine")
    _git(checkout, "checkout", "-q", "main")
    _git(checkout, *_JJ_MOVE)
    for step in steps:
        _git(checkout, *step, check=False)  # it stops at a conflict
    _git(checkout, "restore", "--staged", "a.txt")  # nothing is staged
    _edit(checkout)
    assert _GIT_COMMANDS in _update_output(capsys)


@pytest.mark.parametrize(
    ("add", "commands"),
    [(("add", "-N"), _JJ_COMMANDS), (("add",), _GIT_COMMANDS)],
    ids=["recorded-by-jj", "staged"],
)
def test_edits_with_a_new_file(checkout, capsys, add, commands) -> None:
    """jj marks a new file as intent-to-add. It would drop what somebody staged."""
    _git(checkout, *_JJ_MOVE)
    (checkout / "new.txt").write_text("mine\n", encoding="utf-8")
    _git(checkout, *add, "new.txt")
    assert commands in _update_output(capsys)


def test_edits_keep_git_commands_without_a_jj_program(checkout, capsys, monkeypatch) -> None:
    monkeypatch.setattr(cli_server.shutil, "which", lambda name: None)
    _git(checkout, *_JJ_MOVE)
    _edit(checkout)
    assert _GIT_COMMANDS in _update_output(capsys)


@pytest.mark.parametrize(
    ("moves", "command"),
    [
        ([_JJ_MOVE], _JJ_REBASE),
        ([], "git rebase origin/main    (or: git merge origin/main)"),
        (
            [_JJ_MOVE, ("rm", "-q", "--cached", "a.txt")],
            "git rebase origin/main    (or: git merge origin/main)",
        ),
    ],
    ids=["jj", "git", "jj-and-something-staged"],
)
def test_own_commits_get_the_commands_of_whoever_moved_head(
    checkout, capsys, moves, command
) -> None:
    _edit(checkout)
    _git(checkout, "commit", "-q", "-a", "-m", "mine")
    for move in moves:
        _git(checkout, *move)
    assert f"Reconcile instead:\n      {command}\n" in _update_output(capsys)


@pytest.mark.parametrize(
    ("moves", "command"),
    [([_JJ_MOVE], _JJ_REBASE), ([], "git rebase origin/main")],
    ids=["jj", "git"],
)
def test_a_commit_made_during_the_question_gets_the_same_command(
    checkout, capsys, monkeypatch, moves, command
) -> None:
    def commit_and_confirm(prompt: str = "") -> str:
        _git(checkout, "commit", "-q", "-a", "-m", "mine")
        return "y"

    monkeypatch.setattr("builtins.input", commit_and_confirm)
    for move in moves:
        _git(checkout, *move)
    _edit(checkout)
    out = _update_output(capsys)
    assert "1 local commit(s) appeared on HEAD" in out
    assert f"Reconcile with: {command}\n" in out
