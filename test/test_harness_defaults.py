"""Each harness keeps its own default model and effort (``agent.harness_defaults``).

``agent.model`` and ``agent.reasoning_effort`` were one value for every harness, so a pick
on one harness erased the other's. The saves here go through the two writers people use,
the Settings page's route and ``kirocrew config set``, and what runs is what the session
factory hands the harness.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from _hot_reload_helpers import write_config
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kiro_crew import model_registry
from kiro_crew.agent_sdk.capabilities import capabilities_for
from kiro_crew.config.loader import KiroCrewConfig, config_path, resolve_effective_model
from kiro_crew.config.loader_locations import config_local_path

KIRO_ONLY = "openai.gpt-5.6-sol"
CLAUDE_ONLY = "global.anthropic.claude-opus-5-6[1m]"
CODEX_ONLY = "gpt-5.6-codex"
#: Claude Code and Codex list this one, Kiro Agent does not.
SHARED = "claude-and-codex-model"
#: What a session on each harness said it serves. Nobody lists ``my-own-model``.
SERVED = {
    "kas": ["auto", "claude-opus-5.5", "claude-sonnet-5.6", KIRO_ONLY],
    "claude": ["default", CLAUDE_ONLY, "claude-sonnet-5-5", SHARED],
    "codex": [CODEX_ONLY, SHARED],
    "copilot": ["claude-sonnet-5.5", "gpt-5.6"],
}


@pytest.fixture(autouse=True)
def _harnesses(monkeypatch):
    """Four harnesses with a list each, and a factory that returns what it would start."""
    from kiro_crew import sandbox
    from kiro_crew.agent_sdk.drivers import acp

    monkeypatch.setattr(sandbox, "credential_mask_applies", lambda _mode: True)
    monkeypatch.setattr(
        model_registry,
        "_ADVERTISED_MODELS",
        {capabilities_for(h).model_id_namespace: list(ids) for h, ids in SERVED.items()},
    )
    monkeypatch.setattr(acp, "build_acp_provider", lambda **kwargs: kwargs)


@pytest.fixture
def used_install():
    """Somebody has chatted here before, so this is no first-run setup."""
    from kiro_crew.config.paths import config_dir
    from kiro_crew.kiro_prerequisite_service import _SETUP_COMPLETE_FILENAME

    (config_dir() / _SETUP_COMPLETE_FILENAME).write_text("{}", encoding="utf-8")


def _runs(harness: str | None = None, **session: str) -> tuple[str, str, str]:
    """The harness, model and effort a new session starts with."""
    started = KiroCrewConfig.load().create_provider_factory()(
        session_key="dashboard:new", backend_override=harness, **session
    )
    efforts = list(started["effort_per_model"].values())
    return started["acp_backend"], started["model"], (efforts or [started["unbound_effort"]])[0]


def _agent() -> dict:
    """The ``agent`` section as ``config.json`` holds it."""
    return json.loads(config_path().read_text(encoding="utf-8")).get("agent", {})


def _edit(**agent: object) -> None:
    """Change ``config.json`` the way a text editor, or a version without the map, does."""
    path = config_path()
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    doc["agent"] = {**doc.get("agent", {}), **agent}
    write_config(path, doc)


def _pair(model: str, effort: str = "") -> dict[str, str]:
    return {"model": model, "reasoning_effort": effort}


@web.middleware
async def _owner(request, handler):
    request["user"], request["app"] = "local-app", ""
    request.app["state"].owner_id = ""
    return await handler(request)


async def _patch(key: str, value: object, **body: object) -> tuple[int, dict]:
    from kiro_crew.dashboard.handlers import api_kirocrew_config_patch

    app = web.Application(middlewares=[_owner])
    app["state"] = MagicMock()
    app.router.add_patch("/api/config/kirocrew", api_kirocrew_config_patch)
    async with TestClient(TestServer(app)) as client:
        resp = await client.patch(
            "/api/config/kirocrew", json={"path": key, "value": value, **body}
        )
        return resp.status, await resp.json()


async def _save_on_page(key: str, value: str) -> None:
    status, answer = await _patch(key, value)
    assert status == 200, answer


async def _save_with_config_set(key: str, value: str) -> None:
    from kiro_crew.cli_config import _config_cmd

    args = argparse.Namespace(config_action="set", key=key, value=value, file=None, local=False)
    await asyncio.to_thread(_config_cmd, args)


@pytest.fixture(params=[_save_on_page, _save_with_config_set], ids=["page", "config_set"])
def save(request):
    return request.param


# ── the lost pick ──


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("first", "first_model", "second", "second_model"),
    [
        ("kas", "claude-opus-5.5", "claude", CLAUDE_ONLY),
        ("kas", "claude-sonnet-5.6", "claude", CLAUDE_ONLY),
        ("claude", "claude-sonnet-5-5", "kas", KIRO_ONLY),
        ("copilot", "claude-sonnet-5.5", "claude", CLAUDE_ONLY),
        ("kas", KIRO_ONLY, "claude", CLAUDE_ONLY),
        ("kas", "my-own-model", "codex", CODEX_ONLY),
    ],
)
async def test_a_pick_is_found_again_after_a_pick_on_another_harness(
    save, first, first_model, second, second_model
):
    await save("agent.acp_backend", first)
    await save("agent.model", first_model)
    await save("agent.reasoning_effort", "high")
    picked_first = _runs()

    await save("agent.acp_backend", second)
    await save("agent.model", second_model)
    await save("agent.reasoning_effort", "low")
    picked_second = _runs()

    await save("agent.acp_backend", first)
    assert (_agent()["model"], _agent()["reasoning_effort"]) == (first_model, "high")
    assert _runs() == picked_first
    await save("agent.acp_backend", second)
    assert (_agent()["model"], _agent()["reasoning_effort"]) == (second_model, "low")
    assert _runs() == picked_second


@pytest.mark.asyncio
async def test_three_harnesses_each_find_their_own_pick(save):
    picks = {
        "kas": _pair(KIRO_ONLY, "high"),
        "claude": _pair(CLAUDE_ONLY, "max"),
        "codex": _pair(CODEX_ONLY, "low"),
    }
    for harness, pick in picks.items():
        await save("agent.acp_backend", harness)
        for field, value in pick.items():
            await save(f"agent.{field}", value)

    for harness in ("kas", "codex", "claude", "kas"):
        await save("agent.acp_backend", harness)
        assert {field: _agent()[field] for field in picks[harness]} == picks[harness]


@pytest.mark.asyncio
async def test_a_config_from_before_the_map_keeps_the_pick_made_before_its_switch(save):
    """The harness was switched while the values were shared. The next pick replaces the old
    one in ``agent.model``, so the harnesses that list the old one remember it first."""
    _edit(acp_backend="claude", **_pair(KIRO_ONLY, "high"))

    await save("agent.model", CLAUDE_ONLY)
    await save("agent.acp_backend", "kas")

    assert _runs() == ("kas", KIRO_ONLY, "high")


@pytest.mark.asyncio
async def test_an_effort_alone_is_kept_per_harness_too(save, used_install):
    await save("agent.acp_backend", "claude")
    await save("agent.reasoning_effort", "max")
    await save("agent.acp_backend", "kas")
    await save("agent.reasoning_effort", "low")
    await save("agent.acp_backend", "claude")

    assert _agent()["reasoning_effort"] == "max"


@pytest.mark.asyncio
async def test_an_auto_somebody_ran_on_is_a_choice_that_comes_back(save, used_install):
    """Auto on Kiro Agent, a model on Claude Code: back on Kiro Agent it is Auto again."""
    await save("agent.acp_backend", "claude")
    await save("agent.model", CLAUDE_ONLY)
    await save("agent.acp_backend", "kas")

    assert _agent()["model"] == "auto"
    assert _runs() == ("kas", "", "")


# ── one harness ──


@pytest.mark.asyncio
@pytest.mark.parametrize("harness", sorted(SERVED))
async def test_with_one_harness_the_file_and_the_model_are_as_before(save, harness, used_install):
    _edit(acp_backend=harness)
    for model in (*SERVED[harness], "my-own-model", "auto"):
        await save("agent.model", model)
        for effort in ("high", ""):
            await save("agent.reasoning_effort", effort)
            assert _agent() == {"acp_backend": harness, **_pair(model, effort)}
    KiroCrewConfig.load().save()
    assert not _agent().get("harness_defaults")


@pytest.mark.asyncio
@pytest.mark.parametrize("harness", sorted(SERVED))
async def test_a_model_only_a_harness_never_used_here_lists_starts_no_map(
    save, harness, used_install, monkeypatch
):
    """The catalog Kiro Crew ships lists models of harnesses nobody here has started."""
    namespace = capabilities_for(harness).model_id_namespace
    monkeypatch.setattr(model_registry, "_ADVERTISED_MODELS", {namespace: SERVED[harness]})
    for older in ("claude-opus-4-8", "claude-opus-4.8"):
        _edit(acp_backend=harness, **_pair(older, "high"))
        await save("agent.model", SERVED[harness][-1])
        assert _agent() == {"acp_backend": harness, **_pair(SERVED[harness][-1], "high")}


@pytest.mark.asyncio
async def test_choosing_the_one_harness_in_first_run_setup_starts_no_map(save):
    await save("agent.acp_backend", "claude")
    await save("agent.model", CLAUDE_ONLY)

    assert _agent() == {"acp_backend": "claude", "model": CLAUDE_ONLY}


@pytest.mark.asyncio
async def test_saving_the_harness_already_in_use_starts_no_map(save, used_install):
    _edit(acp_backend="claude", **_pair(CLAUDE_ONLY))
    await save("agent.acp_backend", "claude")

    assert "harness_defaults" not in _agent()


# ── a save names the harness its page showed ──


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["agent.model", "agent.reasoning_effort"])
async def test_a_save_for_a_harness_no_longer_the_default_is_refused(key):
    """Another window switched. The pick must not become the default of the new harness."""
    _edit(acp_backend="claude", **_pair(CLAUDE_ONLY, "max"))
    before = _agent()

    status, answer = await _patch(key, "low", harness="kas")

    assert (status, answer["code"]) == (409, "harness_changed")
    assert answer["error"] == "The default agent harness is now Claude Code."
    assert _agent() == before


@pytest.mark.asyncio
@pytest.mark.parametrize(("stored", "named"), [("claude", "claude"), ("kiro", "kas"), ("", "kiro")])
async def test_a_save_for_the_default_harness_lands(stored, named):
    _edit(acp_backend=stored)

    status, _answer = await _patch("agent.model", "my-own-model", harness=named)

    assert (status, _agent()["model"]) == (200, "my-own-model")


@pytest.mark.asyncio
@pytest.mark.parametrize("odd", [["kas"], {"kas": 1}, 7, True, "no-such-harness"])
async def test_a_harness_the_route_cannot_match_is_refused(odd):
    _edit(acp_backend="kas")

    status, answer = await _patch("agent.model", "my-own-model", harness=odd)

    assert (status, answer["code"]) == (409, "harness_changed")
    assert "model" not in _agent()


def test_a_pick_saved_while_another_window_switches_goes_to_the_harness_it_was_made_for():
    """The route checks the harness before it takes the write lock."""
    from kiro_crew.config.harness_defaults import save_default

    _two_harnesses()
    doc = json.loads(config_path().read_text(encoding="utf-8"))
    save_default(doc, "agent.acp_backend", "kas")
    save_default(doc, "agent.model", "claude-sonnet-5-5", harness="claude")
    write_config(config_path(), doc)

    defaults = KiroCrewConfig.load().agent.default_for
    assert defaults("kas") == ("claude-opus-5.5", "high")
    assert defaults("claude") == ("claude-sonnet-5-5", "max")


# ── what every reader answers for a harness that is not the default ──


def _two_harnesses(**agent: object) -> None:
    _edit(
        acp_backend="claude",
        **_pair(CLAUDE_ONLY, "max"),
        harness_defaults={
            "in_use": "claude",
            "kas": _pair("claude-opus-5.5", "high"),
            "claude": _pair(CLAUDE_ONLY, "max"),
        },
    )
    _edit(**agent)


def test_a_session_on_another_harness_starts_on_that_harness_s_default():
    _two_harnesses()

    assert _runs("kas") == ("kas", "claude-opus-5.5", "high")
    assert _runs()[2] == "max"


@pytest.mark.parametrize("harness", [None, "kas", "claude", "codex"])
def test_the_model_shown_is_the_model_started(harness):
    """One finding of an earlier review: Settings named a model no session used."""
    _two_harnesses()
    cfg = KiroCrewConfig.load()

    shown = resolve_effective_model(cfg, "kirocrew", backend=harness)

    assert cfg.acp_effective_model("kirocrew", shown or None, backend=harness) == _runs(harness)[1]


@pytest.mark.parametrize("kept", ["auto", CLAUDE_ONLY])
@pytest.mark.parametrize(
    ("installed", "starts_on"), [("claude-sonnet-5.6", "claude-sonnet-5.6"), ("my-own-model", "")]
)
def test_the_kiro_agent_file_answers_unless_it_holds_another_harness_s_pick(
    kept, installed, starts_on
):
    """The gateway writes the default in use there. A person can set a model there too."""
    from kiro_crew.config.paths import kiro_agents_dir

    agents = kiro_agents_dir()
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "kirocrew.json").write_text(json.dumps({"name": "kirocrew", "model": installed}))
    entries = {"kas": _pair(kept), "claude": _pair("my-own-model")}
    _two_harnesses(model="my-own-model", harness_defaults={"in_use": "claude", **entries})

    shown = resolve_effective_model(KiroCrewConfig.load(), backend="kas")

    assert (shown, _runs("kas", model_override=shown)[1]) == (starts_on, starts_on)
    if kept == "auto":
        assert _runs("kas")[1] == starts_on


def test_a_harness_nobody_picked_for_uses_the_shared_default_when_it_serves_it():
    _two_harnesses(model=SHARED)

    assert _runs("codex")[1] == SHARED
    assert _runs("copilot")[1] == ""


def test_a_bot_pinned_to_another_harness_s_model_falls_to_its_own_harness_s_default():
    from kiro_crew.config.loader import KiroCrewAgentConfig

    _two_harnesses()
    cfg = KiroCrewConfig.load()
    cfg.agents["atlas"] = KiroCrewAgentConfig(kiro_agent="kirocrew", model=CLAUDE_ONLY)

    assert resolve_effective_model(cfg, "atlas", backend="kas") == "claude-opus-5.5"
    assert resolve_effective_model(cfg, "atlas", backend="claude") == CLAUDE_ONLY
    assert cfg.resolve_session_effort("kirocrew", "atlas", "kas") == "high"


def test_a_spawned_run_looks_the_default_up_for_the_harness_it_was_moved_to():
    """After an ``agent.acp_failover`` hop the run names the harness it hopped to."""
    from kiro_crew.subagent_parts.model_choice import _spawn_effective_model

    _two_harnesses()

    assert _spawn_effective_model("", "", backend="kas") == "claude-opus-5.5"
    assert _spawn_effective_model("", "", backend="codex") == ""


def test_a_changed_default_of_another_harness_reaches_new_sessions():
    from kiro_crew.session_parts.config_apply import _FACTORY_CONFIG_PATHS

    assert "agent.harness_defaults" in _FACTORY_CONFIG_PATHS


# ── files Kiro Crew did not write ──


def test_a_harness_switched_by_hand_brings_its_own_pick_back():
    _two_harnesses(acp_backend="kas")

    assert _runs() == ("kas", "claude-opus-5.5", "high")


def test_a_harness_and_a_model_changed_by_hand_are_both_taken():
    _two_harnesses(acp_backend="kas", model="claude-sonnet-5.6")

    assert _runs() == ("kas", "claude-sonnet-5.6", "high")
    assert _runs("claude")[2] == "max"


def test_an_effort_changed_by_hand_is_for_the_harness_in_use_only():
    _two_harnesses(reasoning_effort="low")

    assert _runs()[2] == "low"
    assert _runs("kas")[2] == "high"


def test_a_map_that_does_not_name_the_harness_in_use_gives_it_its_own_entry():
    _two_harnesses(acp_backend="kas")
    entries = _agent()["harness_defaults"]
    del entries["in_use"]
    _edit(harness_defaults=entries)

    assert _runs() == ("kas", "claude-opus-5.5", "high")


@pytest.mark.asyncio
async def test_a_model_the_harness_does_not_run_never_replaces_its_remembered_pick(save):
    """A version without the map picked it on Claude Code, then switched to Kiro Agent."""
    _two_harnesses(acp_backend="kas", model=SHARED)

    assert _runs()[1] == "claude-opus-5.5"
    await save("agent.acp_backend", "claude")
    assert _agent()["model"] == SHARED


@pytest.mark.asyncio
async def test_an_older_version_used_in_between_loses_neither_pick(save):
    """It runs and saves ``agent.model`` alone, and keeps the map it does not know."""
    await save("agent.acp_backend", "kas")
    await save("agent.model", "claude-opus-5.5")
    await save("agent.acp_backend", "claude")
    await save("agent.model", CLAUDE_ONLY)
    assert _agent()["model"] == CLAUDE_ONLY

    _edit(acp_backend="kas")
    _edit(model=KIRO_ONLY)
    assert _runs()[1] == KIRO_ONLY

    await save("agent.acp_backend", "claude")
    assert _agent()["model"] == CLAUDE_ONLY
    await save("agent.acp_backend", "kas")
    assert _agent()["model"] == KIRO_ONLY


@pytest.mark.parametrize(
    "broken",
    [
        [],
        "kas",
        7,
        True,
        {"in_use": 3},
        {"kas": []},
        {"kas": {"model": 5, "reasoning_effort": "loud"}},
    ],
)
def test_a_map_that_makes_no_sense_leaves_the_default_in_use_alone(broken):
    _edit(acp_backend="claude", **_pair(CLAUDE_ONLY, "max"), harness_defaults=broken)

    assert _runs() == ("claude", CLAUDE_ONLY, "max")
    assert _runs("kas")[1] == ""


@pytest.mark.asyncio
async def test_a_save_keeps_harnesses_and_fields_it_does_not_know(save):
    newer = {"model": "x-1", "fallback_model": "x-2"}
    _two_harnesses(
        harness_defaults={
            "in_use": "claude",
            "from-an-edition": newer,
            "claude": {**_pair(CLAUDE_ONLY, "max"), "fallback_model": "opus"},
        }
    )
    await save("agent.model", "claude-sonnet-5-5")

    kept = _agent()["harness_defaults"]
    assert kept["from-an-edition"] == newer
    assert kept["claude"] == {**_pair("claude-sonnet-5-5", "max"), "fallback_model": "opus"}


def test_an_entry_named_kiro_is_kiro_agent_s():
    _two_harnesses(harness_defaults={"in_use": "claude", "kiro": _pair("claude-sonnet-5.6")})

    assert _runs("kas")[1] == "claude-sonnet-5.6"


# ── the running gateway sees the edit happen ──


def _settle(old: KiroCrewConfig) -> None:
    from kiro_crew.config.harness_defaults import settle_outside_edit

    settle_outside_edit(old, KiroCrewConfig.load())


def _edit_while_running(**agent: object) -> None:
    old = KiroCrewConfig.load()
    _edit(**agent)
    _settle(old)


def _default_for(harness: str) -> tuple[str, str]:
    return KiroCrewConfig.load().agent.default_for(harness)


def test_a_first_switch_by_hand_remembers_the_harness_it_left():
    _edit(acp_backend="kas", **_pair("claude-opus-5.5", "high"))
    _edit_while_running(acp_backend="claude")
    _edit(model=CLAUDE_ONLY)
    _edit(acp_backend="kas")

    assert _runs() == ("kas", "claude-opus-5.5", "high")


@pytest.mark.parametrize(
    ("stopped", "running", "claude", "kiro"),
    [
        (
            {"reasoning_effort": "low"},
            {"acp_backend": "kas"},
            (CLAUDE_ONLY, "low"),
            ("claude-opus-5.5", "high"),
        ),
        (
            {"model": "auto"},
            {"acp_backend": "kas"},
            ("auto", "max"),
            ("claude-opus-5.5", "high"),
        ),
        (
            {"acp_backend": "kas", "model": "claude-sonnet-5.6"},
            {"acp_backend": "claude"},
            (CLAUDE_ONLY, "max"),
            ("claude-sonnet-5.6", "high"),
        ),
        # The file still says "max", which is Claude Code's.
        (
            {"acp_backend": "kas"},
            {"model": "claude-sonnet-5.6"},
            (CLAUDE_ONLY, "max"),
            ("claude-sonnet-5.6", "high"),
        ),
    ],
)
def test_an_edit_made_while_it_was_stopped_stays_with_its_harness(stopped, running, claude, kiro):
    """The map does not hold that edit yet when the next one switches the harness."""
    _two_harnesses()
    _edit(**stopped)
    _edit_while_running(**running)

    assert (_default_for("claude"), _default_for("kas")) == (claude, kiro)


def test_a_harness_first_used_after_a_stopped_switch_keeps_what_it_ran():
    """The pair is still the last harness's, so only the missing entry tells it was used."""
    _two_harnesses(acp_backend="codex")
    _edit_while_running(acp_backend="kas")

    assert _default_for("codex") == (CLAUDE_ONLY, "max")


def test_an_editor_that_still_holds_the_old_file_does_not_drop_the_map():
    _edit(acp_backend="kas", **_pair("claude-opus-5.5", "high"))
    _edit_while_running(acp_backend="claude")
    old = KiroCrewConfig.load()
    write_config(config_path(), {"agent": {"acp_backend": "claude", **_pair(CLAUDE_ONLY, "max")}})
    _settle(old)

    assert _default_for("claude") == (CLAUDE_ONLY, "max")
    assert _default_for("kas") == ("claude-opus-5.5", "high")


def test_a_model_the_overlay_sets_is_not_remembered_as_the_file_s_own():
    _edit(acp_backend="kas", **_pair("claude-opus-5.5", "high"))
    write_config(config_local_path(), {"agent": {"model": "claude-sonnet-5.6"}})
    _edit_while_running(acp_backend="claude")
    config_local_path().unlink()

    assert _default_for("kas") == ("claude-opus-5.5", "high")


def test_a_start_on_a_broken_file_starts_no_map_once_it_is_repaired(used_install):
    repaired = {"acp_backend": "claude", **_pair(CLAUDE_ONLY, "max")}
    config_path().write_text('{"agent": {', encoding="utf-8")
    old = KiroCrewConfig.load()
    write_config(config_path(), {"agent": repaired})
    _settle(old)

    assert _agent() == repaired


def _config_edit(monkeypatch, *removed: str, **agent: object) -> None:
    """``kirocrew config edit``, with an editor that makes these changes."""
    from kiro_crew import cli_config

    def editor(_editor: str, path: Path) -> int:
        doc = json.loads(path.read_text(encoding="utf-8"))
        kept = {key: value for key, value in doc["agent"].items() if key not in removed}
        path.write_text(json.dumps({**doc, "agent": {**kept, **agent}}), encoding="utf-8")
        return 0

    monkeypatch.setattr(cli_config, "_run_editor", editor)
    cli_config._config_cmd(argparse.Namespace(config_action="edit"))


def test_config_edit_keeps_both_picks_while_kiro_crew_is_stopped(monkeypatch):
    _edit(acp_backend="claude", **_pair(CLAUDE_ONLY, "max"))
    _config_edit(monkeypatch, acp_backend="kas")
    _config_edit(monkeypatch, **_pair("claude-opus-5.5", "high"))
    _config_edit(monkeypatch, reasoning_effort="low")
    _config_edit(monkeypatch, acp_backend="claude")

    assert _runs()[2] == "max"
    assert _default_for("claude") == (CLAUDE_ONLY, "max")
    assert _default_for("kas") == ("claude-opus-5.5", "low")


def test_config_edit_with_one_harness_starts_no_map(monkeypatch, used_install):
    _edit(acp_backend="claude", **_pair(CLAUDE_ONLY, "max"))
    _config_edit(monkeypatch, **_pair("claude-sonnet-5-5", "low"))

    assert _agent() == {"acp_backend": "claude", **_pair("claude-sonnet-5-5", "low")}


def test_a_map_deleted_in_config_edit_stays_deleted(monkeypatch):
    _two_harnesses()
    _config_edit(monkeypatch, "harness_defaults")

    assert _agent() == {"acp_backend": "claude", **_pair(CLAUDE_ONLY, "max")}


@pytest.mark.asyncio
async def test_nothing_is_written_after_kiro_crew_s_own_save(save):
    _two_harnesses()
    old = KiroCrewConfig.load()
    await save("agent.acp_backend", "kas")
    await save("agent.model", "claude-sonnet-5.6")
    written = config_path().stat().st_mtime_ns

    _settle(old)

    assert config_path().stat().st_mtime_ns == written


def test_an_edit_that_cannot_be_recorded_is_still_in_force(monkeypatch, caplog):
    from kiro_crew.config import harness_defaults
    from kiro_crew.config.loader import ConfigWriteRefused

    _two_harnesses()
    old = KiroCrewConfig.load()
    _edit(acp_backend="kas")

    def refuse(**_kwargs):
        raise ConfigWriteRefused("not now")

    monkeypatch.setattr(harness_defaults, "update_config_locked", refuse)
    _settle(old)

    assert "not now" in caplog.text
    assert _runs() == ("kas", "claude-opus-5.5", "high")


# ── the default harness is not the one config.json names ──


@pytest.mark.asyncio
async def test_an_overlay_s_harness_is_the_one_a_pick_is_kept_for(save):
    _two_harnesses()
    write_config(config_local_path(), {"agent": {"acp_backend": "kas"}})
    assert _runs() == ("kas", "claude-opus-5.5", "high")

    await save("agent.model", "claude-sonnet-5.6")

    assert _runs()[:2] == ("kas", "claude-sonnet-5.6")
    config_local_path().unlink()
    assert _runs()[2] == "max"
    assert KiroCrewConfig.load().agent.model == CLAUDE_ONLY


@pytest.mark.asyncio
async def test_a_pick_for_a_stand_in_leaves_the_stored_harness_s_default_alone():
    """This install cannot use the harness config.json names, so Kiro Agent stands in."""
    _edit(acp_backend="from-an-edition", **_pair("x-1", "high"))

    status, answer = await _patch("agent.model", KIRO_ONLY, harness="kas")

    assert status == 200, answer
    assert _runs()[:2] == ("kas", KIRO_ONLY)
    assert (_agent()["acp_backend"], _agent()["model"]) == ("from-an-edition", "x-1")


def test_a_harness_policy_moved_at_start_up_runs_its_own_default():
    """Start-up narrows ``acp_backend`` in memory, after the file was read."""
    _two_harnesses()
    cfg = KiroCrewConfig.load()
    cfg.agent.acp_backend = "kas"

    assert cfg.agent.default_for(None) == ("claude-opus-5.5", "high")


# ── what the pages read ──


def _slot_state(slot: object) -> SimpleNamespace:
    sessions = MagicMock()
    sessions.get_provider.return_value = None
    sessions.active_providers.return_value = []
    return SimpleNamespace(_slots={slot.key: slot}, sessions=sessions)


async def _selection(slot: object) -> dict:
    from kiro_crew.dashboard.chat_handlers import api_chat_slot_selection_capabilities

    app = web.Application()
    app["state"] = _slot_state(slot)
    app.router.add_get("/slots/{slot}", api_chat_slot_selection_capabilities)
    async with TestClient(TestServer(app)) as client:
        resp = await client.get(f"/slots/{slot.key}")
        assert resp.status == 200
        return await resp.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("several", [True, False])
async def test_a_chat_on_another_harness_names_the_default_it_runs(several):
    from kiro_crew.dashboard.state import _ChatSlot

    _two_harnesses(member_acp_backend="kas")
    if not several:
        _edit(harness_defaults={})

    answer = await _selection(_ChatSlot("member-helper"))

    named = (answer.get("inherited_model"), answer.get("inherited_effort"))
    assert named == (("claude-opus-5.5", "high") if several else (None, None))


@pytest.mark.asyncio
@pytest.mark.parametrize(("default", "bots"), [("claude", "kas"), ("kas", "claude")])
async def test_a_normal_chat_with_a_bot_on_another_harness_names_the_default_it_runs(default, bots):
    """It runs on the default harness, while the Bot's own page names the Bot's harness's."""
    from kiro_crew.dashboard.state import _ChatSlot

    _two_harnesses()
    kept = {**_agent()["harness_defaults"], "in_use": default}
    _edit(acp_backend=default, **kept[default], harness_defaults=kept)
    doc = json.loads(config_path().read_text(encoding="utf-8"))
    doc["agents"] = {"mate": {"kiro_agent": "kirocrew", "acp_backend": bots}}
    write_config(config_path(), doc)
    slot = _ChatSlot("chat-1")
    slot.agent = "mate"

    answer = await _selection(slot)

    assert answer["backend"] == default
    assert _pair(answer["inherited_model"], answer["inherited_effort"]) == kept[default]
