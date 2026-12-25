"""nvm under the XDG layout, at the two lookups beside ``env``'s own Node scan.

nvm's installer puts its root at ``$XDG_CONFIG_HOME/nvm`` (default
``~/.config/nvm``) when that variable is set. ``kiro_crew.env`` finds that root
for its own Node scan. Two more lookups find nvm, and both read nvm's roots
from the same ``env._NVM_ROOTS`` list:

- ``kiro_crew.apps.backend._resolve_nvm_path`` looks for ``<root>/nvm.sh`` before it
  takes npm from beside the node on PATH, through :func:`kiro_crew.env.nvm_dirs`;
- :func:`kiro_crew.env.nvm_version_bin_dirs` lists nvm's version dirs for an app
  that keeps its own Node search list, the scan an app backend reads as
  ``backend_sdk.nvm_version_bin_dirs``.

Each test builds its layout under ``tmp_path``. No stdlib attribute is patched.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import kiro_crew.apps.backend as bmod
from kiro_crew import env as env_mod
from kiro_crew import platform_compat


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake HOME (``USERPROFILE`` too, for Windows) with no nvm env set."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("HOMEDRIVE", raising=False)
    monkeypatch.delenv("HOMEPATH", raising=False)
    monkeypatch.delenv("NVM_DIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    assert os.path.expanduser("~") == str(home)
    return home


def _version_bin(root: Path, version: str) -> Path:
    d = root / "versions" / "node" / version / "bin"
    d.mkdir(parents=True)
    return d


# --- the shared root list ---


def test_nvm_dirs_default_puts_legacy_first_then_xdg_default(home: Path) -> None:
    assert env_mod.nvm_dirs() == (str(home / ".nvm"), str(home / ".config" / "nvm"))


def test_nvm_dirs_follow_an_absolute_xdg_config_home(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert env_mod.nvm_dirs() == (str(home / ".nvm"), str(tmp_path / "xdg" / "nvm"))


def test_nvm_dirs_ignore_a_relative_xdg_config_home(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative-config")
    assert env_mod.nvm_dirs() == (str(home / ".nvm"), str(home / ".config" / "nvm"))


def test_nvm_version_bin_dirs_is_nvms_share_of_the_all_versions_scan(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One mechanism: the helper the app uses returns exactly the nvm entries
    ``node_all_bin_dirs`` holds, in the same order, so the two cannot drift."""
    monkeypatch.setattr(env_mod, "_HOMEBREW_NODE_KEG_ROOT", str(tmp_path / "no-homebrew"))
    monkeypatch.delenv("MISE_DATA_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    legacy_old = _version_bin(home / ".nvm", "v9.11.2")
    legacy_new = _version_bin(home / ".nvm", "v20.1.0")
    xdg = _version_bin(home / ".config" / "nvm", "v26.3.1")
    asdf = home / ".asdf" / "installs" / "nodejs" / "22.0.0" / "bin"
    asdf.mkdir(parents=True)  # another manager: in the full scan, not nvm's share

    expected = (str(legacy_new), str(legacy_old), str(xdg))
    assert env_mod.nvm_version_bin_dirs() == expected
    env_mod._node_all_bin_dirs.cache_clear()
    try:
        all_dirs = env_mod.node_all_bin_dirs()
    finally:
        env_mod._node_all_bin_dirs.cache_clear()
    assert str(asdf) in all_dirs
    nvm_roots = env_mod.nvm_dirs()
    assert tuple(d for d in all_dirs if d.startswith(nvm_roots)) == expected


# --- apps/backend.py: _resolve_nvm_path ---


@pytest.mark.skipif(platform_compat.IS_WINDOWS, reason="the nvm resolver is POSIX-only")
@pytest.mark.parametrize(
    ("nvm_sh_in", "settings", "found"),
    [
        pytest.param("home/.nvm", {}, True, id="legacy-root"),
        pytest.param("home/.config/nvm", {}, True, id="xdg-default"),
        pytest.param("xdg/nvm", {"XDG_CONFIG_HOME": "{tmp}/xdg"}, True, id="xdg-config-home"),
        pytest.param(
            "home/.config/nvm", {"XDG_CONFIG_HOME": "{tmp}/xdg"}, False, id="xdg-over-the-default"
        ),
        pytest.param("rel/nvm", {"XDG_CONFIG_HOME": "rel"}, False, id="relative-xdg-ignored"),
        pytest.param("home/.config/nvm", {"XDG_CONFIG_HOME": ""}, True, id="empty-xdg-is-unset"),
        pytest.param("explicit", {"NVM_DIR": "{tmp}/explicit"}, True, id="nvm-dir"),
        pytest.param("home/.nvm", {"NVM_DIR": "{tmp}/absent"}, False, id="nvm-dir-no-fallback"),
        pytest.param("home/.nvm", {"NVM_DIR": ""}, True, id="empty-nvm-dir-is-unset"),
    ],
)
def test_backend_looks_for_nvm_sh_in_nvms_roots(
    home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    nvm_sh_in: str,
    settings: dict[str, str],
    found: bool,
) -> None:
    node_dir = tmp_path / "node"
    for folder in (node_dir, tmp_path / nvm_sh_in):
        folder.mkdir(parents=True)
    (tmp_path / nvm_sh_in / "nvm.sh").touch()
    for name in ("node", "npm"):
        (node_dir / name).touch(mode=0o755)
    monkeypatch.setenv("PATH", str(node_dir))
    for name, value in settings.items():
        monkeypatch.setenv(name, value.format(tmp=tmp_path))
    for name in ("node", "npm"):
        assert bmod._resolve_nvm_path(name) == (str(node_dir / name) if found else None)


def test_backend_windows_still_returns_before_any_nvm_probe(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (home / ".config" / "nvm").mkdir(parents=True)
    (home / ".config" / "nvm" / "nvm.sh").write_text("# nvm\n", encoding="utf-8")
    monkeypatch.setattr(bmod.platform_compat, "IS_WINDOWS", True)
    monkeypatch.setattr(bmod, "_nvm_dirs", lambda: pytest.fail("nvm roots read on Windows"))
    assert bmod._resolve_nvm_path("node") is None


# --- nvm_version_bin_dirs: the version dirs an app's own Node search reads ---


def _nvm_bins() -> list[Path]:
    return [Path(path) for path in env_mod.nvm_version_bin_dirs()]


def test_version_dirs_find_an_xdg_default_nvm_root(home: Path) -> None:
    d = _version_bin(home / ".config" / "nvm", "v26.3.1")
    assert _nvm_bins() == [d]


def test_version_dirs_follow_xdg_config_home_over_the_default(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen = _version_bin(tmp_path / "xdg" / "nvm", "v22.9.0")
    _version_bin(home / ".config" / "nvm", "v24.0.0")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert _nvm_bins() == [chosen]


def test_version_dirs_ignore_a_relative_xdg_config_home(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _version_bin(tmp_path / "relative-config" / "nvm", "v22.0.0")  # under the cwd
    default = _version_bin(home / ".config" / "nvm", "v20.0.0")
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative-config")
    assert _nvm_bins() == [default]


def test_version_dirs_treat_an_empty_xdg_config_home_as_unset(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    default = _version_bin(home / ".config" / "nvm", "v20.0.0")
    monkeypatch.setenv("XDG_CONFIG_HOME", "")
    assert _nvm_bins() == [default]


def test_version_dirs_keep_legacy_nvm_first_and_newest_first(home: Path) -> None:
    """``~/.nvm`` before the XDG root, newest numeric version first in each:
    ``v20`` outranks ``v9``, which a plain string sort gets backwards."""
    legacy_old = _version_bin(home / ".nvm", "v9.11.2")
    legacy_new = _version_bin(home / ".nvm", "v20.1.0")
    xdg = _version_bin(home / ".config" / "nvm", "v26.3.1")
    assert _nvm_bins() == [legacy_new, legacy_old, xdg]
