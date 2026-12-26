"""jj's own conflict files stay out of the Git panel, and nobody's real file does.

While the commit below the working copy has a conflict, jj (https://jj-vcs.dev) keeps a
copy of the whole project for each side and each base in git's HEAD, and with three sides or
more an entry in git's index. None of them is on disk. These tests build that state with
plain git, the way jj 0.47 and 0.48 leave it.
"""

from __future__ import annotations

import os
import subprocess
from functools import partial
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from dashboard_owner_helpers import as_owner
from git_maintenance_helpers import git_maintenance_off_entries

from kiro_crew.dashboard.handlers import api_project_git_branch_diff, api_project_git_status
from kiro_crew.dashboard.handlers import files as files_mod
from kiro_crew.testing.wait import FALLBACK_TIMEOUT_SECS

FIRST_COPY = ".jjconflict-base-0/app.py"
# More files than either route shows, and every one sorts before the real files.
COPIES = [
    FIRST_COPY,
    *(f".jjconflict-side-{side}/f{n:03d}.txt" for side in (0, 1) for n in range(250)),
    "JJ-CONFLICT-README",
]


class _State:
    def __init__(self, project: str) -> None:
        self._slots = {"s0": MagicMock(project=project, _git_repos=())}


@pytest.fixture(autouse=True)
def passthrough_sandbox(_floor_monkeypatch):
    """Run Git unwrapped; production answers 503 when no sandbox backend exists."""
    _floor_monkeypatch.setattr(
        files_mod,
        "sandboxed_spawn_argv",
        lambda argv, mode="standard", **kw: (list(argv), dict(kw.get("env") or os.environ), None),
    )


@pytest.fixture(autouse=True)
def mock_sel():
    with patch("kiro_crew.dashboard.handlers.sel") as m:
        m.return_value = MagicMock()
        yield m.return_value


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "T",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "T",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    env.update(git_maintenance_off_entries(env))
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        check=True,
        capture_output=True,
        env=env,
        input=stdin,
        timeout=FALLBACK_TIMEOUT_SECS,
    ).stdout


def _write(repo: Path, name: str, body: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(body)


def _jj_repo(tmp_path: Path, header: bytes = b"jj:trees") -> Path:
    """``feature``, one commit past ``main``: an edit of ``app.py``, and the copies in HEAD only."""
    repo = tmp_path / "proj"
    _write(repo, "app.py", "one\n")
    _write(repo, "sub/old.txt", "old\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")
    _git(repo, "switch", "-qc", "feature")
    _write(repo, "app.py", "one\ntwo\n")
    for name in COPIES:
        _write(repo, name, "copy\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "conflict")
    commit = _git(repo, "cat-file", "commit", "HEAD")
    marked = commit.replace(b"\n\n", b"\n" + header + b" " + b"0" * 40 + b"\n\n", 1)
    head = _git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=marked)
    _git(repo, "reset", "-q", "--soft", head.decode().strip())
    _git(repo, "rm", "-rqf", ".jjconflict-*", "JJ-CONFLICT-README")
    (repo / ".jj").mkdir()
    return repo


async def _get(route: str, project: Path) -> dict:
    app = web.Application()
    app["state"] = _State(str(project))
    app.router.add_get("/status", api_project_git_status)
    app.router.add_get("/branch-diff", api_project_git_branch_diff)
    async with TestClient(TestServer(as_owner(app))) as client:
        resp = await client.get(f"/{route}", params={"path": str(project)})
        assert resp.status == 200
        return await resp.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("folder", [".", "sub"], ids=["repository", "folder-inside-it"])
async def test_status_lists_only_the_persons_files(
    tmp_path: Path, monkeypatch, folder: str
) -> None:
    # As in a large project: a listing with the copies in it is over the limit.
    monkeypatch.setattr(
        files_mod, "_run_git_bounded", partial(files_mod._run_git_bounded, cap=4096)
    )
    repo = _jj_repo(tmp_path)
    blob = _git(repo, "rev-parse", "HEAD:JJ-CONFLICT-README").strip()
    # jj's entry for a conflict of three sides or more.
    marker = b"100644 " + blob + b" 2\t.jj-do-not-resolve-this-conflict\n"
    _git(repo, "update-index", "--index-info", stdin=marker)
    _write(repo, "app.py", "one\ntwo\nthree\n")
    _write(repo, ".jjconflict-notes/mine.txt", "a person's own\n")
    (repo / "sub/old.txt").unlink()

    body = await _get("status", repo / folder)

    columns = ("status", "path", "additions", "deletions")
    assert [tuple(f.get(column) for column in columns) for f in body["files"]] == [
        ("M", "app.py", 1, 0),
        ("D", "sub/old.txt", 0, 1),
        ("?", ".jjconflict-notes/mine.txt", None, None),
    ]
    assert "truncated" not in body


@pytest.mark.asyncio
async def test_branch_diff_shows_only_the_persons_files(tmp_path: Path) -> None:
    body = await _get("branch-diff", _jj_repo(tmp_path))

    headers = [line for line in body["diff"].splitlines() if line.startswith("diff --git ")]
    assert (headers, body["omitted"]) == (["diff --git a/app.py b/app.py"], 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case", ["plain-git", "committed-by-a-person", "on-disk", "deleted-from-disk", "literal"]
)
async def test_a_file_with_such_a_name_is_listed_as_before(
    tmp_path: Path, monkeypatch, case: str
) -> None:
    """Outside that one state, or when a person has such a file, the list is today's."""
    repo = _jj_repo(tmp_path, header=b"other" if case == "committed-by-a-person" else b"jj:trees")
    expected = FIRST_COPY
    if case == "plain-git":
        (repo / ".jj").rmdir()
    elif case == "on-disk":
        _write(repo, "JJ-CONFLICT-README", "a person's own, not added yet\n")
    elif case == "deleted-from-disk":
        expected = ".jjconflict-base-0.md"  # sorts before the copies, so it is a row shown
        _write(repo, expected, "a person's own\n")
        _git(repo, "add", expected)
        (repo / expected).unlink()
    elif case == "literal":
        monkeypatch.setenv("GIT_LITERAL_PATHSPECS", "1")

    body = await _get("status", repo)

    assert ("D", expected) in [(f["status"], f["path"]) for f in body["files"]]
    assert body["truncated"] is True
