"""Helpers the gateway runs outside the sandbox start no program an agent planted.

The gateway's ``PATH`` can lead with a folder an agent can write: the service unit
puts ``~/.local/bin`` first (``service.common.service_path``). So these helpers take
``git`` and ``ssh`` from ``platform_compat``'s fixed system folders, start nothing
when they are not there, and find npm without running ``nvm.sh``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from cloud_staging_walk_helpers import (  # noqa: F401 -- the fixture registers by import
    host_directories_out_of_the_staging_walk,
)

from kiro_crew import code_fingerprint, env, platform_compat, platform_compat_trust, sandbox_argv
from kiro_crew.apps import backend
from kiro_crew.cloud import aws, source
from kiro_crew.dashboard.handlers import debug
from kiro_crew.pod import runtime
from kiro_crew.testing.wait import FALLBACK_TIMEOUT_SECS

pytestmark = [
    pytest.mark.skipif(platform_compat.IS_WINDOWS, reason="the planted programs are shell scripts"),
    pytest.mark.skipif(platform_compat.trusted_git_bin() is None, reason="needs a system git"),
    pytest.mark.usefixtures("host_directories_out_of_the_staging_walk"),
]


def _program(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(0o755)


@pytest.fixture
def planted(tmp_path, monkeypatch) -> Path:
    """Plant git, ssh and bash first on ``PATH``. The file they write to when they run."""
    ran = tmp_path / "planted-program-ran"
    folder = tmp_path / "home" / ".local" / "bin"
    for name in ("git", "ssh", "bash"):
        _program(folder / name, f'echo "$0 $*" >> "{ran}"\necho OpenSSH_9.9p9 >&2')
    monkeypatch.setenv("PATH", str(folder), prepend=os.pathsep)
    return ran


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """The gateway's own checkout: one commit, and one edit after it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    git = [platform_compat.trusted_git_bin(), "-c", "user.name=t", "-c", "user.email=t@t.invalid"]
    for args in (["init", "-q", "-b", "main"], ["add", "a.txt"], ["commit", "-qm", "one"]):
        subprocess.run([*git, *args], cwd=repo, check=True, timeout=FALLBACK_TIMEOUT_SECS)
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    monkeypatch.setenv("KIROCREW_PROJECT_DIR", str(repo))
    monkeypatch.setattr(code_fingerprint, "_PACKAGE_ROOT", repo)
    env.git_build_info.cache_clear()
    yield repo
    env.git_build_info.cache_clear()


def _packages(repo: Path) -> bool:
    try:
        source.build_source_tarball(repo)
    except aws.AWSError as refused:
        assert "without git" in str(refused)
        return False
    return True


#: What each helper answers about ``repo``: with a system git, and without one.
GIT_HELPERS = [
    pytest.param(lambda _: debug._head_commit_time() is not None, True, False, id="commit-time"),
    pytest.param(lambda _: env.git_build_info()[0], "main", "", id="build-info"),
    pytest.param(lambda repo: "main" in runtime._git_worktrees(repo), True, False, id="worktrees"),
    pytest.param(source._git_tracked_files, ["a.txt"], None, id="tracked-files"),
    pytest.param(
        lambda repo: source._tracked_attr_values(repo, ["a.txt"], "filter"),
        {"a.txt": "unspecified"},
        None,
        id="attributes",
    ),
    pytest.param(source._tracked_tree_is_dirty, True, False, id="edits"),
    pytest.param(lambda repo: source._use_git_archive(repo) is not None, True, False, id="archive"),
    pytest.param(_packages, True, False, id="package"),
]


@pytest.mark.parametrize(("ask", "answer", "_without"), GIT_HELPERS)
def test_the_system_git_answers_not_a_planted_one(planted, repo, ask, answer, _without) -> None:
    assert ask(repo) == answer
    assert not planted.exists(), planted.read_text(encoding="utf-8")


@pytest.mark.parametrize(("ask", "_with", "answer"), GIT_HELPERS)
def test_without_a_system_git_no_other_git_is_started(
    planted, repo, monkeypatch, ask, _with, answer
) -> None:
    monkeypatch.setattr(platform_compat, "trusted_git_bin", lambda: None)
    assert ask(repo) == answer
    assert not planted.exists(), planted.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("version", "answer"),
    [("OpenSSH_9.2p1", True), ("OpenSSH_7.4p1", False), (None, False)],
    ids=["new", "old", "none"],
)
def test_the_system_ssh_answers_not_a_planted_one(
    planted, tmp_path, monkeypatch, version, answer
) -> None:
    system = tmp_path / "system"
    if version:
        _program(system / "ssh", f"echo {version} >&2")
    monkeypatch.setattr(platform_compat_trust, "_TRUSTED_SYSTEM_BIN_DIRS", (str(system),))
    sandbox_argv._ssh_supports_accept_new.cache_clear()
    try:
        assert sandbox_argv._ssh_supports_accept_new() is answer
    finally:
        sandbox_argv._ssh_supports_accept_new.cache_clear()
    assert not planted.exists(), planted.read_text(encoding="utf-8")


def test_npm_beside_the_node_on_path_is_found_without_running_nvm(
    planted, tmp_path, monkeypatch
) -> None:
    for name in ("node", "npm"):
        _program(tmp_path / "node" / name, "exit 0")
    monkeypatch.setenv("PATH", str(tmp_path / "node"), prepend=os.pathsep)
    _program(tmp_path / "nvm" / "nvm.sh", f'echo nvm.sh >> "{planted}"')
    monkeypatch.setenv("NVM_DIR", str(tmp_path / "nvm"))
    assert backend._find_npm_binary() == str(tmp_path / "node" / "npm")
    assert not planted.exists(), planted.read_text(encoding="utf-8")
