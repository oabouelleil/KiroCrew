"""What a jj repository's own files say. Nothing here starts jj, and only :func:`_kept_by_git` git.

jj keeps its repository in ``.jj`` at the top of a checkout. When git works there too, ``.git``
is beside it. In a second workspace ``.jj/repo`` is a file that names the main folder's. A lookup
that knows only ``.git`` walks past a jj repository without one, and answers for a git repository
further up.

A clone can bring a ``.jj`` along, so nothing here follows a link inside one, or a pointer to a
network share: on Windows either connects to a host with the user's credentials.
"""

from __future__ import annotations

import os
import subprocess

from kiro_crew import platform_compat

#: Largest pointer or ``HEAD`` file read.
_POINTER_LIMIT = 64 * 1024
#: Largest log of ``HEAD`` or ``packed-refs`` file read, about 50,000 lines.
# shortcut: a longer one counts as unreadable, so the answer is git; read the end of the log
# instead when a repository with one turns up.
_LOG_LIMIT = 8 * 1024 * 1024

#: What git keeps in its folder until a command that stopped half way is finished or aborted.
#: Not ``sequencer``: ``git reset --hard`` can leave that one behind for good, and jj does too.
_UNFINISHED_IN_GIT = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "BISECT_LOG",
    "rebase-merge",
    "rebase-apply",
)


def holds_jj_repository(folder: str) -> bool:
    """Whether *folder* is the top of a jj checkout.

    ``.jj/repo`` decides: a file in a second workspace, a folder with a ``store`` in the main
    one. An empty ``.jj``, or a ``.jj/repo`` folder without a ``store``, is no repository.
    """
    dot_jj = os.path.join(folder, ".jj")
    if not os.path.lexists(dot_jj):
        return False
    repository = os.path.join(dot_jj, "repo")
    store = os.path.join(repository, "store")
    if any(platform_compat.is_link_or_junction(path) for path in (dot_jj, repository, store)):
        return False
    return os.path.isfile(repository) or os.path.isdir(store)


def jj_root(start: str) -> str | None:
    """The top of the jj checkout *start* is in, or ``None`` when a ``.git`` is nearer than one.

    Like git, it never looks above the nearest ``.git``, or into a ``GIT_CEILING_DIRECTORIES``
    entry above *start*: a parent folder can be slow to answer.
    """
    from kiro_crew.dashboard.git_repo_touches import _ceiling_dirs  # circular

    current, ceilings = os.path.realpath(start), _ceiling_dirs()
    while not holds_jj_repository(current):
        parent = os.path.dirname(current)
        has_git = os.path.lexists(os.path.join(current, ".git"))
        if has_git or parent == current or parent in ceilings:
            return None
        current = parent
    return current


def root_without_git(start: str) -> str | None:
    """:func:`jj_root`, or ``None`` when git answers for it.

    It does when a ``.git`` is beside that ``.jj``, or when a git repository further up keeps the
    checkout's files. Otherwise git has no answer, or one about a repository that is not the
    checkout's, so a caller about to ask it says "not a git repository" instead. A ``GIT_DIR`` in
    the environment names git's repository whatever the folder is, so there git is still asked.
    """
    if "GIT_DIR" in os.environ:
        return None
    root = jj_root(start)
    if root is None or os.path.lexists(os.path.join(root, ".git")) or _kept_by_git(root):
        return None
    return root


def _kept_by_git(root: str) -> bool:
    """Whether a git repository further up has files of the jj checkout *root* in its index.

    Then the ``.jj`` came with a clone, or somebody tried jj there and went on with git. A copy
    of that repository has the files, so git answers as it does without the ``.jj``.
    """
    folder = os.path.dirname(root)
    while not os.path.lexists(os.path.join(folder, ".git")):
        parent = os.path.dirname(folder)
        if parent == folder:
            return False
        folder = parent
    from kiro_crew.dashboard.handlers.worktree import _run_git  # circular

    asked = ["--literal-pathspecs", "ls-files", "--error-unmatch", "--", root]
    try:
        answer = _run_git(asked, folder)
    except (OSError, RuntimeError, subprocess.SubprocessError):  # no sandbox, no git or no answer
        return True
    # 1 is git's "no such file". Any other failure is git's to explain, as without the .jj.
    return answer.returncode != 1


def used_with_jj(root: str) -> bool:
    """Whether the folder at the real path *root* is the top of a checkout worked on with jj.

    It is not while git moved it last, or while a git repository further up keeps its files.
    """
    if not holds_jj_repository(root):
        return False
    if os.path.lexists(os.path.join(root, ".git")):
        return jj_moved_last(root)
    return not _kept_by_git(root)


def jj_moved_last(root: str) -> bool:
    """Whether jj, not git, moved the checkout at *root* last. ``.jj`` and ``.git`` are both there.

    While a git merge, rebase, cherry-pick, revert or bisect is unfinished it is git: jj's next
    move would delete what is left to do. git's log does not show one that has not moved ``HEAD``
    yet.

    When jj moves the checkout it leaves ``HEAD`` on no branch and writes "export from jj" in
    git's log of ``HEAD``. So it is jj while ``HEAD`` is on no branch and nobody has switched
    since jj's last line. jj leaves that log off when it adds the ``.git`` later. Without one it
    is jj while ``HEAD`` is on no branch and not newer than jj's newest operation.

    A ``.git`` that jj does not use, such as one from a later ``git init``, has no line of jj's.
    There it is jj until git has a commit. Then the later of git's last move and jj's newest
    operation decides.

    Where times decide, it is git if jj has recorded nothing since ``.jj`` was made, copied or
    cloned.

    A file that cannot be read, or is not as jj or git writes it, means git.
    """
    try:
        return _jj_moved_last(os.path.realpath(root))
    except (OSError, ValueError, IndexError):
        return False


def _jj_moved_last(root: str) -> bool:
    """:func:`jj_moved_last`, raising for what it cannot read."""
    git_folder = _git_folder(os.path.join(root, ".git"))
    if any(os.path.lexists(os.path.join(git_folder, name)) for name in _UNFINISHED_IN_GIT):
        return False
    head_file = os.path.join(git_folder, "HEAD")
    head = _read(head_file, _POINTER_LIMIT).strip()
    head_written = os.lstat(head_file).st_mtime
    log: list[str] = []
    log_path = os.path.join(git_folder, "logs", "HEAD")
    if os.path.lexists(log_path):
        log = [line for line in _read(log_path, _LOG_LIMIT).split("\n") if line]

    repository = _jj_repository(root)
    newest_operation = _newest_operation(repository)
    # jj writes this file once, so it dates ``.jj``.
    made = os.lstat(os.path.join(repository, "op_heads", "type")).st_mtime
    store = os.path.join(repository, "store")
    target = _followed(store, _read(os.path.join(store, "git_target"), _POINTER_LIMIT))
    shared_git_folder = _shared_git_folder(git_folder)
    if not os.path.samefile(shared_git_folder, _shared_git_folder(_git_folder(target))):
        branch_file = _file_of_the_branch(head, shared_git_folder)
        moves = [head_written]
        if log:
            moves.append(int(log[-1].partition("\t")[0].split()[-2]))
        elif head.startswith("ref:") and branch_file is None:
            return True
        # ``git gc`` writes packed-refs too, so beside a log its time says nothing.
        packed_refs = os.path.join(shared_git_folder, "packed-refs")
        if branch_file and not (log and branch_file == packed_refs):
            moves.append(os.lstat(branch_file).st_mtime)
        return max(moves) <= newest_operation and made + 1 < newest_operation

    if head.startswith("ref:"):
        return False
    if not log:
        return head_written <= newest_operation and made + 1 < newest_operation
    for line in reversed(log):
        message = line.partition("\t")[2]
        if message == "export from jj":
            return True
        if message.startswith("checkout:"):
            return False
    return False


def _read(path: str, limit: int) -> str:
    """The text of the file at *path*. Raises ``OSError`` when it cannot be read whole."""
    from kiro_crew.hooks import safe_read_prefix

    data = safe_read_prefix(path, limit + 1, canonical_gate=True)
    if data is None or len(data) > limit:
        raise OSError(f"cannot read {path}")
    return data.decode("utf-8", "surrogateescape")


def _followed(folder: str, pointer: str) -> str:
    """The path *pointer* names in the real *folder*. Raises ``OSError`` across a link or to a share."""
    from kiro_crew.hooks import is_unc_shape

    target = os.path.normpath(os.path.join(folder, pointer))
    if (
        is_unc_shape(target)
        or platform_compat.first_linked_ancestor(target)
        or platform_compat.is_link_or_junction(target)
    ):
        raise OSError(f"not following {target}")
    return target


def _jj_repository(root: str) -> str:
    """The folder that holds the jj repository of the checkout at the real path *root*."""
    dot_jj = os.path.join(root, ".jj")
    repository = os.path.join(dot_jj, "repo")
    if os.path.isfile(repository):
        return _followed(dot_jj, _read(repository, _POINTER_LIMIT))
    return repository


def _git_folder(dot_git: str) -> str:
    """Git's own folder behind *dot_git*, which is a file in a linked worktree or a submodule."""
    if os.path.isdir(dot_git):
        return os.path.realpath(dot_git)
    pointer = _read(dot_git, _POINTER_LIMIT).removeprefix("gitdir:").strip()
    return _followed(os.path.dirname(dot_git), pointer)


def _shared_git_folder(git_folder: str) -> str:
    """The repository's git folder, which a linked worktree's own *git_folder* names."""
    pointer = os.path.join(git_folder, "commondir")
    if not os.path.lexists(pointer):
        return git_folder
    return _followed(git_folder, _read(pointer, _POINTER_LIMIT).strip())


def _file_of_the_branch(head: str, shared_git_folder: str) -> str | None:
    """Where git keeps the commit of the branch that *head*, the text of ``HEAD``, names.

    ``None`` on no branch, and while the branch has no commit.
    """
    tables = os.path.join(shared_git_folder, "reftable", "tables.list")
    if os.path.lexists(tables):
        return tables
    branch = head.removeprefix("ref:").strip()
    if not branch.startswith("refs/heads/"):
        return None
    loose = os.path.join(shared_git_folder, branch)
    if os.path.lexists(loose):
        return loose
    packed_refs = os.path.join(shared_git_folder, "packed-refs")
    if not os.path.lexists(packed_refs):
        return None
    refs = _read(packed_refs, _LOG_LIMIT).split("\n")
    return packed_refs if any(line.endswith(f" {branch}") for line in refs) else None


def _newest_operation(repository: str) -> float:
    """When jj last recorded an operation. Raises ``ValueError`` when there is none."""
    with os.scandir(_followed(repository, os.path.join("op_heads", "heads"))) as heads:
        return max(head.stat(follow_symlinks=False).st_mtime for head in heads)
