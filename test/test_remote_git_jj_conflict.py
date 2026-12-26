"""jj's own conflict files stay out of a remote session's Git view and archive notice.

While the commit below the working copy has a conflict, jj (https://jj-vcs.dev) keeps a
copy of the whole project for each side and each base in git's HEAD, and with three sides or
more an entry in git's index. None of them is on disk. These tests build that state with
plain git, the way jj 0.47 and 0.48 leave it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from kiro_crew.coder.session_browse import summarize_unsaved
from kiro_crew.remote_session import workspace_tools
from kiro_crew.testing.wait import FALLBACK_TIMEOUT_SECS

COPIES = [
    ".jjconflict-base-0/app.py",
    *(f".jjconflict-side-{side}/f{n:03d}.txt" for side in (0, 1) for n in range(100)),
    "JJ-CONFLICT-README",
]


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        check=True,
        capture_output=True,
        input=stdin,
        timeout=FALLBACK_TIMEOUT_SECS,
    ).stdout


def _write(repo: Path, name: str, body: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(body)


def _jj_repo(tmp_path: Path, header: bytes = b"jj:trees") -> Path:
    """A repository whose HEAD has the copies in it; they are neither on disk nor in the index."""
    repo = tmp_path / "proj"
    for name in ("app.py", "sub/old.txt", *COPIES):
        _write(repo, name, "one\n")
    _git(repo, "init", "-q", "-b", "feature")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "conflict")
    commit = _git(repo, "cat-file", "commit", "HEAD")
    marked = commit.replace(b"\n\n", b"\n" + header + b" " + b"0" * 40 + b"\n\n", 1)
    head = _git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=marked)
    _git(repo, "reset", "-q", "--soft", head.decode().strip())
    _git(repo, "rm", "-rqf", ".jjconflict-*", "JJ-CONFLICT-README")
    (repo / ".jj").mkdir()
    return repo


def _status(folder: Path) -> dict[str, Any]:
    return workspace_tools._git_read(workspace_tools.Workspace(str(folder)), "git_status", "")


@pytest.mark.parametrize("folder", [".", "sub"], ids=["repository", "folder-inside-it"])
def test_only_the_persons_files_are_listed_and_counted(
    tmp_path: Path, monkeypatch, folder: str
) -> None:
    # As in a large project: a listing with the copies in it is over the limit.
    monkeypatch.setattr(workspace_tools, "MAX_READ_BYTES", 4096)
    repo = _jj_repo(tmp_path)
    blob = _git(repo, "rev-parse", "HEAD:JJ-CONFLICT-README").strip()
    # jj's entry for a conflict of three sides or more.
    marker = b"100644 " + blob + b" 2\t.jj-do-not-resolve-this-conflict\n"
    _git(repo, "update-index", "--index-info", stdin=marker)
    _write(repo, "app.py", "one\ntwo\n")
    _write(repo, ".jjconflict-notes/mine.txt", "a person's own\n")
    (repo / "sub/old.txt").unlink()

    answer = _status(repo / folder)

    assert answer["output"].split("\0") == [
        "## feature",
        " M app.py",
        " D sub/old.txt",
        "?? .jjconflict-notes/mine.txt",
        "",
    ]
    notice = summarize_unsaved(answer["output"], truncated=answer["truncated"])
    assert notice == "3 uncommitted files, branch feature was never pushed"


def test_with_nothing_else_to_list_the_notice_still_comes(tmp_path: Path) -> None:
    """The commit with the conflict is on this machine only, so archiving must not be silent."""
    repo = _jj_repo(tmp_path)
    _git(repo, "checkout", "-q", "--detach")  # jj leaves HEAD on no branch

    notice = summarize_unsaved(_status(repo)["output"]) or ""
    assert notice.startswith(f"{len(COPIES)} uncommitted files")

    _write(repo, "app.py", "one\ntwo\n")
    notice = summarize_unsaved(_status(repo)["output"]) or ""
    assert notice.startswith("1 uncommitted file")


@pytest.mark.parametrize(
    "case",
    [
        "plain-git",
        "committed-by-a-person",
        "on-disk",
        "deleted-from-disk",
        "cat-file",
        "cat-file-fails",
        "ls-files",
        "ls-files-fails",
    ],
)
def test_otherwise_the_list_is_the_one_git_gives(tmp_path: Path, monkeypatch, case: str) -> None:
    """Outside that one state, when a person has such a file, or when git hangs or fails."""
    repo = _jj_repo(tmp_path, header=b"other" if case == "committed-by-a-person" else b"jj:trees")
    _write(repo, "app.py", "one\ntwo\n")
    if case == "plain-git":
        # A git repository inside a jj repository.
        (repo / ".jj").rename(tmp_path / ".jj")
    elif case == "on-disk":
        _write(repo, "JJ-CONFLICT-README", "a person's own, not added yet\n")
    elif case == "deleted-from-disk":
        _write(repo, ".jjconflict-base-0.md", "a person's own\n")
        _git(repo, "add", ".jjconflict-base-0.md")
        (repo / ".jjconflict-base-0.md").unlink()
    run_grouped = workspace_tools._run_grouped
    asked: list[str] = []

    def run(argv, **kwargs):
        asked.extend(argv)
        if case in argv:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        reply = run_grouped(argv, **kwargs)
        if case.removesuffix("-fails") in argv:
            reply.returncode = 1
        return reply

    monkeypatch.setattr(workspace_tools, "_run_grouped", run)

    answer = _status(repo / "sub")

    listing = _git(repo, "status", "--porcelain=v1", "-z", "--branch", "--untracked-files=all")
    assert answer["output"] == listing.decode()
    assert COPIES[0] in answer["output"]
    if case == "plain-git":
        assert {"cat-file", "ls-files"}.isdisjoint(asked)
