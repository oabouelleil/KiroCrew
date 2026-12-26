"""jj repositories in the lookups that ask "is this folder in a repository, and where is its top?".

Without a ``.jj`` every lookup keeps git's answer. A jj repository without a ``.git`` is no git
repository, and one further up is never shown for it. No test needs jj: the ``.jj`` folders are
written by hand, as jj 0.48.0 leaves them.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from crewmate_worktree_helpers import (  # noqa: F401 - git_here_fixture is a fixture
    _commit_in,
    _git,
    _init,
    git_here_fixture,
)
from test_worktree_create import _passthrough_spawn

from conftest import requires_symlinks
from kiro_crew import crewmate_worktree, git_coord, jj_repository, project_scan
from kiro_crew.dashboard import git_repo_touches
from kiro_crew.dashboard.handlers import files, worktree
from kiro_crew.subagent_worktree import completion_note


def _jj(root: Path, git_target: str = "git") -> None:
    """Make *root* a jj repository's main folder. *git_target* says where git's data is."""
    repository = root / ".jj" / "repo"
    (repository / "store").mkdir(parents=True)
    (repository / "store" / "git_target").write_text(git_target, encoding="utf-8")
    (repository / "op_heads" / "heads").mkdir(parents=True)
    (repository / "op_heads" / "type").touch()
    (repository / "op_heads" / "heads" / "0a").touch()


def _jj_workspace(root: Path, main: Path) -> None:
    """Make *root* a second workspace of the jj repository in *main*."""
    (root / ".jj").mkdir(parents=True)
    pointer = os.path.relpath(main / ".jj" / "repo", root / ".jj")
    (root / ".jj" / "repo").write_text(pointer, encoding="utf-8")


# ── the five lookups ──


def _plain_repository(top: Path) -> str:
    _init(top / "asked")
    return "asked"


def _linked_worktree(top: Path) -> str:
    _init(top / "main")
    _git(top / "main", "worktree", "add", "-q", "--detach", str(top / "asked"))
    return "asked"


def _submodule(top: Path) -> str:
    _init(top / "library")
    _init(top / "super")
    add = ("-c", "protocol.file.allow=always", "submodule", "--quiet", "add")
    _git(top / "super", *add, str(top / "library"), "asked")
    return "super/asked"


def _worktree_of_a_bare_repository(top: Path) -> str:
    _init(top / "source")
    _git(top, "clone", "-q", "--bare", "source", "bare")
    _git(top / "bare", "worktree", "add", "-q", "--detach", str(top / "asked"))
    return "asked"


def _bare_data_beside_a_git_file(top: Path) -> str:
    _init(top / "source")
    _git(top, "clone", "-q", "--bare", "source", "asked/.bare")
    (top / "asked" / ".git").write_text("gitdir: ./.bare\n", encoding="utf-8")
    return "asked"


def _empty_git_folder(top: Path) -> str:
    _init(top / "outer")
    (top / "outer" / "asked" / ".git").mkdir(parents=True)
    return "outer/asked"


def _no_log(top: Path) -> str:
    _init(top / "asked")
    shutil.rmtree(top / "asked" / ".git" / "logs")
    return "asked"


def _reftable(top: Path) -> str:
    try:
        _git(top, "init", "-q", "--ref-format=reftable", "asked")
    except subprocess.CalledProcessError:
        pytest.skip("this git has no reftable format")
    return "asked"


def _damaged_jj(top: Path) -> str:
    """An empty ``.jj``, one with only a ``.gitignore`` and one without a store, below a ``.git``."""
    _init(top / "outer")
    asked = top / "outer" / "middle" / "asked"
    (asked / "deep" / ".jj").mkdir(parents=True)
    (asked / ".jj").mkdir()
    (asked / ".jj" / ".gitignore").write_text("/*\n", encoding="utf-8")
    (asked.parent / ".jj" / "repo").mkdir(parents=True)
    return "outer/middle/asked"


def _jj_beside_git(top: Path) -> str:
    _init(top / "asked")
    _jj(top / "asked", "../../../.git")
    return "asked"


def _git_inside_jj(top: Path) -> str:
    _jj(top / "outer")
    _init(top / "outer" / "asked")
    return "outer/asked"


def _git_worktree_inside_jj(top: Path) -> str:
    _init(top / "main")
    _jj(top / "outer")
    _git(top / "main", "worktree", "add", "-q", "--detach", str(top / "outer" / "asked"))
    return "outer/asked"


def _second_workspace_with_git(top: Path) -> str:
    _init(top / "main")
    _jj(top / "main", "../../../.git")
    _git(top / "main", "worktree", "add", "-q", "--detach", str(top / "asked"))
    _jj_workspace(top / "asked", top / "main")
    return "asked"


def _jj_without_git(top: Path) -> str:
    """Read as a pattern, its name would fit the folder beside it, whose files git keeps."""
    _init(top / "outer")
    (top / "outer" / "asked1").mkdir()
    _commit_in(str(top / "outer"), "asked1/kept.txt", "kept by git")
    _jj(top / "outer" / "asked[1]")
    return "outer/asked[1]"


def _second_workspace_without_git(top: Path) -> str:
    _init(top / "outer")
    _jj(top / "outer", "../../../.git")
    _jj_workspace(top / "outer" / "asked", top / "outer")
    return "outer/asked"


def _jj_in_a_folder_that_git_keeps(top: Path) -> str:
    """Somebody committed the ``.jj``, or tried jj there and went on with git."""
    _init(top / "outer")
    _jj(top / "outer" / "asked")
    _commit_in(str(top / "outer"), "asked/kept.txt", "kept by git")
    return "outer/asked"


async def _answers(top: Path, folder: Path) -> tuple:
    """What the chip, a separate copy, the new chat's copy and a task run say about *folder*."""
    roots = [
        await asyncio.to_thread(lookup, str(folder))
        for lookup in (
            git_repo_touches.find_git_root,
            crewmate_worktree.repo_root,
            worktree._git_toplevel,
        )
    ]
    shown = [root and Path(root).relative_to(top).as_posix() for root in roots]
    return (*shown, await git_coord._is_git_repo(str(folder)))


def _project(folder: Path) -> tuple[bool, bool]:
    """What the website learns about *folder*: is it in a git repository, and is jj used there?"""
    info = files._resolve_project_git(str(folder))[2]
    return info["repo"], info.get("jj", False)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("build", "expected", "signals"),
    [
        (_plain_repository, ("asked", "asked", "asked", True), ("git",)),
        (_linked_worktree, ("asked", "main", "asked", True), ()),
        (_submodule, ("super/asked", None, "super/asked", True), ()),
        (_worktree_of_a_bare_repository, ("asked", None, "asked", True), ()),
        (_bare_data_beside_a_git_file, ("asked", None, None, True), ()),
        (_empty_git_folder, ("outer/asked", "outer", "outer", True), ("git",)),
        (_no_log, ("asked", "asked", "asked", True), ("git",)),
        (_reftable, ("asked", "asked", "asked", True), ("git",)),
        (_damaged_jj, ("outer", "outer", "outer", True), ()),
        (_jj_beside_git, ("asked", "asked", "asked", True), ("git",)),
        (_git_inside_jj, ("outer/asked", "outer/asked", "outer/asked", True), ("git",)),
        (_git_worktree_inside_jj, ("outer/asked", "main", "outer/asked", True), ()),
        (_second_workspace_with_git, ("asked", "main", "asked", True), ("jj",)),
        (_jj_without_git, (None, None, None, False), ("jj",)),
        (_second_workspace_without_git, (None, None, None, False), ("jj",)),
        (_jj_in_a_folder_that_git_keeps, (None, "outer", "outer", True), ("jj",)),
    ],
)
async def test_the_lookups_answer_for_the_nearest_repository(
    build, expected, signals, tmp_path, monkeypatch, git_here  # noqa: F811
):
    """Up to the jj rows, these are git's answers from before the lookups knew jj."""
    monkeypatch.setattr(git_coord, "sandboxed_spawn_argv", _passthrough_spawn)
    top = tmp_path.resolve()
    asked = top / build(top)
    (asked / "deep").mkdir(exist_ok=True)
    project_list = project_scan.scan(top).candidates
    offered = {candidate.path: candidate.signals for candidate in project_list}
    assert offered.get(str(asked), ()) == signals
    assert {candidate.tier for candidate in project_list} == {project_scan.Tier.AUTO}
    in_git = expected[-1]
    if not in_git:
        assert files._probe_git_dir(str(asked), {}) == (128, "fatal: not a git repository")
    assert await _answers(top, asked) == expected
    assert await _answers(top, asked / "deep") == expected
    assert _project(asked) == (expected[0] is not None, not in_git)


def test_git_is_still_asked_when_the_environment_names_its_repository(tmp_path, monkeypatch):
    _jj(tmp_path / "asked")
    assert jj_repository.root_without_git(str(tmp_path / "asked")) is not None
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere" / ".git"))
    assert jj_repository.root_without_git(str(tmp_path / "asked")) is None


@pytest.mark.parametrize("make", [Path.mkdir, Path.touch, None], ids=["folder", "file", "ceiling"])
def test_the_way_up_ends_where_gits_does(make, tmp_path, monkeypatch):
    """A parent folder can be slow to answer, such as an automounted home."""
    asked = tmp_path.resolve() / "asked"
    (asked / "deep").mkdir(parents=True)
    if make:
        make(asked / ".git")
    else:
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(asked.parent))
    looked_at, lexists = [], os.path.lexists
    monkeypatch.setattr(os.path, "lexists", lambda path: looked_at.append(path) or lexists(path))
    assert jj_repository.jj_root(str(asked / "deep")) is None
    names = ("deep/.jj", "deep/.git", ".jj", ".git")
    assert looked_at == [os.path.join(asked, *name.split("/")) for name in names]


def test_a_git_that_cannot_start_leaves_the_answer_to_git(tmp_path, monkeypatch):
    def refused(*args, **kwargs):
        raise worktree.SandboxUnavailable("no sandbox")

    asked = tmp_path.resolve() / "outer" / "asked"
    _jj(asked)
    (tmp_path / "outer" / ".git").mkdir()
    monkeypatch.setattr(worktree, "_run_git", refused)
    assert jj_repository.root_without_git(str(asked)) is None
    assert not jj_repository.used_with_jj(str(asked))


# ── who moved the checkout last ──

ON_A_BRANCH = "ref: refs/heads/main"
ON_NO_BRANCH = "1" * 40
JJ_MOVED = "export from jj"
GIT_SWITCHED = "checkout: moving from main to topic"


def _moved(dot_git: Path, head: str, *messages: str, seconds: int = 1_000) -> None:
    """Write git's ``HEAD`` and the log of its moves, one a second, the last at *seconds*."""
    (dot_git / "logs").mkdir(parents=True, exist_ok=True)
    (dot_git / "HEAD").write_text(f"{head}\n", encoding="utf-8")
    first = seconds - len(messages) + 1
    lines = [
        f"{'0' * 40} {'1' * 40} T <t@example.com> {first + number} +0000\t{message}\n"
        for number, message in enumerate(messages)
    ]
    (dot_git / "logs" / "HEAD").write_text("".join(lines), encoding="utf-8")


def _jj_worked_at(root: Path, seconds: float) -> None:
    """Date jj's newest operation."""
    os.utime(root / ".jj" / "repo" / "op_heads" / "heads" / "0a", (seconds, seconds))


@pytest.mark.parametrize(
    ("head", "messages", "by_jj"),
    [
        (ON_NO_BRANCH, [JJ_MOVED], True),
        (ON_NO_BRANCH, [GIT_SWITCHED, JJ_MOVED], True),
        (ON_NO_BRANCH, [JJ_MOVED, "commit: made with git on no branch"], True),
        (ON_NO_BRANCH, [JJ_MOVED, GIT_SWITCHED], False),
        (ON_NO_BRANCH, ["clone: from elsewhere"], False),
        (ON_A_BRANCH, [JJ_MOVED, GIT_SWITCHED], False),
        (ON_A_BRANCH, [JJ_MOVED], False),
    ],
)
def test_git_moved_it_last_once_somebody_switches_or_is_on_a_branch(
    head, messages, by_jj, tmp_path
):
    _jj(tmp_path, "../../../.git")
    _moved(tmp_path / ".git", head, *messages)
    assert jj_repository.jj_moved_last(str(tmp_path)) is by_jj


@pytest.mark.parametrize(
    ("head", "head_written", "made", "by_jj"),
    [
        (ON_NO_BRANCH, 1_999, 900, True),
        (ON_NO_BRANCH, 2_001, 900, False),
        (ON_A_BRANCH, 1_999, 900, False),
        (ON_NO_BRANCH, 1_999, 2_000, False),  # a copy: nothing recorded since
    ],
)
def test_without_a_log_the_newer_of_head_and_jjs_operation_decides(
    head, head_written, made, by_jj, tmp_path
):
    """jj leaves git's log off when it adds the ``.git`` later."""
    _jj(tmp_path, "../../../.git")
    os.utime(tmp_path / ".jj" / "repo" / "op_heads" / "type", (made, made))
    _moved(tmp_path / ".git", head)
    shutil.rmtree(tmp_path / ".git" / "logs")
    os.utime(tmp_path / ".git" / "HEAD", (head_written, head_written))
    _jj_worked_at(tmp_path, 2_000)
    assert jj_repository.jj_moved_last(str(tmp_path)) is by_jj


@pytest.mark.parametrize(
    ("head", "newer", "logged", "made", "by_jj"),
    [
        (ON_A_BRANCH, None, True, 900, True),
        (ON_A_BRANCH, "logs/HEAD", True, 900, False),
        (ON_A_BRANCH, "HEAD", True, 900, False),
        (ON_A_BRANCH, "refs/heads/main", True, 900, False),
        (ON_A_BRANCH, "packed-refs", True, 900, True),  # git gc writes it too
        (ON_A_BRANCH, "packed-refs", False, 900, False),
        (ON_A_BRANCH, "reftable/tables.list", False, 900, False),
        (ON_A_BRANCH, "HEAD", False, 900, True),  # git init, and no commit yet
        (ON_NO_BRANCH, "HEAD", False, 900, False),
        (ON_A_BRANCH, None, True, 1_999, True),
        (ON_A_BRANCH, None, True, 2_000, False),  # a clone or a copy: nothing recorded since
    ],
)
def test_beside_a_git_that_jj_does_not_use_the_last_move_decides(
    head, newer, logged, made, by_jj, tmp_path
):
    """jj's newest operation is from second 2,000, as is git's last log line. *newer* is later."""
    _jj(tmp_path)
    repository = tmp_path / ".jj" / "repo"
    (repository / "store" / "git").mkdir()
    os.utime(repository / "op_heads" / "type", (made, made))
    _jj_worked_at(tmp_path, 2_000.5)
    dot_git = tmp_path / ".git"
    _moved(dot_git, head, "commit: with git", seconds=2_000 + (newer == "logs/HEAD"))
    os.utime(dot_git / "HEAD", (1_000, 1_000))
    if not logged:
        shutil.rmtree(dot_git / "logs")
    if newer:
        (dot_git / newer).parent.mkdir(parents=True, exist_ok=True)
        if not (dot_git / newer).exists():
            (dot_git / newer).write_text(f"{'1' * 40} refs/heads/main\n", encoding="utf-8")
        os.utime(dot_git / newer, (2_001, 2_001))
    assert jj_repository.jj_moved_last(str(tmp_path)) is by_jj


@pytest.mark.parametrize("gitdir", ["../main/.git/worktrees/asked", "../main/.git/modules/asked"])
@pytest.mark.parametrize(
    ("head", "messages", "by_jj"),
    [(ON_A_BRANCH, ["commit: with git"], False), (ON_NO_BRANCH, [JJ_MOVED], True)],
)
def test_a_git_file_is_followed_when_jj_names_it_too(gitdir, head, messages, by_jj, tmp_path):
    """In a linked worktree and a submodule ``git_target`` names the ``.git`` file beside ``.jj``."""
    asked = tmp_path / "asked"
    _jj(asked, "../../../.git")
    (asked / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    git_folder = (asked / gitdir).resolve()
    _moved(git_folder, head, *messages)
    if "worktrees" in gitdir:
        (git_folder / "commondir").write_text("../..\n", encoding="utf-8")
    _jj_worked_at(asked, 2_000)
    assert jj_repository.jj_moved_last(str(asked)) is by_jj


@pytest.mark.parametrize("linked", [False, True], ids=["main-folder", "linked-worktree"])
@pytest.mark.parametrize(
    ("left", "command", "way_back"),
    [
        ("MERGE_HEAD", "merge side", "merge --abort"),
        ("CHERRY_PICK_HEAD", "cherry-pick side", "cherry-pick --abort"),
        ("REVERT_HEAD", "revert --no-commit HEAD", "revert --abort"),
        ("BISECT_LOG", "bisect start", "bisect reset"),
        ("rebase-merge", "rebase side", "rebase --abort"),
        ("rebase-apply", "rebase --apply side", "rebase --abort"),
    ],
)
def test_an_unfinished_git_command_means_git_until_it_ends(
    left, command, way_back, linked, tmp_path, git_here  # noqa: F811
):
    asked = main = tmp_path / "main"
    _init(main)
    _git(main, "switch", "-q", "-c", "side")
    _commit_in(str(main), "README.md", "side")
    _git(main, "switch", "-q", "main")
    _commit_in(str(main), "README.md", "main")
    _git(main, "switch", "-q", "--detach")
    if linked:
        asked = tmp_path / "asked"
        _git(main, "worktree", "add", "-q", "--detach", str(asked))
        (main / ".git" / left).touch()  # another checkout's does not count
    _jj(asked, "../../../.git")
    git_folder = Path(_git(asked, "rev-parse", "--absolute-git-dir"))
    _moved(git_folder, _git(asked, "rev-parse", "HEAD"), JJ_MOVED)
    assert jj_repository.jj_moved_last(str(asked)) is True

    with contextlib.suppress(subprocess.CalledProcessError):  # most stop at a conflict
        _git(asked, *command.split())
    names = jj_repository._UNFINISHED_IN_GIT
    assert [name for name in names if (git_folder / name).exists()] == [left]
    assert jj_repository.jj_moved_last(str(asked)) is False
    _git(asked, *way_back.split())
    assert jj_repository.jj_moved_last(str(asked)) is True


def test_what_a_reset_leaves_of_a_cherry_pick_is_no_unfinished_command(tmp_path):
    """``git reset --hard`` keeps ``sequencer``, and it can stay there for good."""
    _jj(tmp_path, "../../../.git")
    _moved(tmp_path / ".git", ON_NO_BRANCH, JJ_MOVED)
    (tmp_path / ".git" / "sequencer").mkdir()
    assert jj_repository.jj_moved_last(str(tmp_path)) is True


@pytest.mark.parametrize(
    "lost",
    [
        ".git/HEAD",
        ".jj/repo/store/git_target",
        ".jj/repo/op_heads/heads/0a",
        "a log line",
        "the end of a long log",
    ],
)
def test_what_cannot_be_read_means_git(lost, tmp_path, monkeypatch):
    _jj(tmp_path, "../../../.git")
    _moved(tmp_path / ".git", ON_NO_BRANCH, JJ_MOVED)
    assert jj_repository.jj_moved_last(str(tmp_path)) is True
    if lost == "a log line":
        (tmp_path / ".git" / "logs" / "HEAD").write_text("\0", encoding="utf-8")
    elif lost == "the end of a long log":
        size = (tmp_path / ".git" / "logs" / "HEAD").stat().st_size
        monkeypatch.setattr(jj_repository, "_LOG_LIMIT", size - 1)
    else:
        (tmp_path / lost).unlink()
    assert jj_repository.jj_moved_last(str(tmp_path)) is False


# ── the sentence about a separate copy ──


def test_the_website_learns_that_a_project_is_worked_on_with_jj(tmp_path):
    top = tmp_path.resolve()
    _jj(top / "app", "../../../.git")
    _jj_workspace(top / "second", top / "app")
    (top / "app" / "docs").mkdir()
    _moved(top / "app" / ".git", ON_NO_BRANCH, JJ_MOVED)
    assert _project(top / "app") == (True, True)
    assert _project(top / "app" / "docs") == (True, False)  # only the top folder says so
    assert _project(top / "second") == (False, True)

    _moved(top / "app" / ".git", ON_A_BRANCH, JJ_MOVED, GIT_SWITCHED)
    assert _project(top / "app") == (True, False)


@requires_symlinks
def test_no_link_that_a_clone_brought_along_is_followed(tmp_path):
    top = tmp_path.resolve()
    _jj(top / "real")
    (top / "linked" / ".jj").mkdir(parents=True)
    (top / "linked" / ".jj" / "repo").symlink_to(top / "real" / ".jj" / "repo")
    assert not jj_repository.holds_jj_repository(str(top / "linked"))
    (top / "way").symlink_to(top / "real")
    (top / "end").symlink_to(top / "real" / ".jj" / "repo")
    for name, pointer in (("through", "../../way/.jj/repo"), ("onto", "../../end")):
        (top / name / ".jj").mkdir(parents=True)
        (top / name / ".jj" / "repo").write_text(pointer, encoding="utf-8")
        with pytest.raises(OSError, match="not following"):
            jj_repository._jj_repository(str(top / name))


def test_no_path_to_a_network_share_is_followed(tmp_path):
    with pytest.raises(OSError, match="not following"):
        jj_repository._followed(str(tmp_path.resolve()), "//host/share/.jj/repo")


def test_an_isolated_run_says_why_it_got_no_copy_or_that_jj_does_not_work_in_it(
    tmp_path, git_here  # noqa: F811
):
    top = tmp_path.resolve()
    _jj(top / "app")
    (top / "app" / "docs").mkdir()
    with pytest.raises(crewmate_worktree.WorktreeRefused) as refused:
        crewmate_worktree.make_run_worktree(str(top / "app" / "docs"), "0" * 16, [str(top)])
    assert str(refused.value) == (
        "isolate: no copy was made, because Kiro Crew makes copies with git, "
        f"and {top / 'app'} has no .git"
    )

    _init(top / "both")
    made = crewmate_worktree.make_run_worktree(str(top / "both"), "1" * 16, [str(top)])
    assert "jj" not in completion_note("1" * 16, made)
    _jj(top / "both", "../../../.git")
    assert "jj" not in completion_note("1" * 16, made)
    _moved(top / "both" / ".git", _git(top / "both", "rev-parse", "HEAD"), JJ_MOVED)
    assert "; jj does not work in it)" in completion_note("1" * 16, made)
