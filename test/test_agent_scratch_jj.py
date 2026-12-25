"""The scratch sweep keeps a dead tree that holds a jj workspace.

The folders are written by hand, so no jj runs. A workspace made with
``jj workspace add`` holds a ``.jj`` folder whose ``repo`` is a file naming the
main repository, and it can hold no ``.git``.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from test_agent_scratch import _snapshot

from kiro_crew import agent_scratch as sc


@pytest.fixture
def dead(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A scratch tree whose owner is dead and which no process uses."""
    monkeypatch.setattr(sc, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(sc, "_pgroup_alive", lambda pid: False)
    monkeypatch.setattr(sc.agent_scratch_users, "scratch_users", lambda root, keys: {})
    path = sc.allocate_scratch("jjwork")
    sc.record_owner(path, 2**22 - 1)
    return path


def _workspace(at: Path) -> None:
    (at / ".jj" / "working_copy").mkdir(parents=True)
    (at / ".jj" / "repo").write_text("../../../main/.jj/repo")
    (at / "draft.txt").write_text("not recorded yet\n")


def _sweep() -> int:
    return sc.sweep_dead_scratch(now=time.time() + 2 * sc._UNOWNED_GRACE_SECONDS)


@pytest.mark.parametrize("where", [".", "work/src/pkg", "node_modules", "env", "env/src/pkg"])
def test_a_tree_holding_a_jj_workspace_is_moved_whole(dead: Path, where: str) -> None:
    _workspace(dead / where)
    # Named like an install, but inside ``.jj``: never stripped.
    (dead / where / ".jj" / "node_modules").mkdir()
    if where.startswith("env"):
        (dead / "env" / "pyvenv.cfg").write_text("home = /usr/bin\n")
    before = _snapshot(dead)

    assert _sweep() == 0
    (moved,) = sc.quarantine_dir().iterdir()
    assert _snapshot(moved) == before


def test_a_jj_workspace_only_in_a_rebuildable_dir_is_not_work(dead: Path) -> None:
    _workspace(dead / "work" / "node_modules" / "dep")

    assert _sweep() == 1
    assert not dead.exists()
    assert not sc.quarantine_dir().exists()
