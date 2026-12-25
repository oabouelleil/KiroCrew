"""A session's model picker lists the models of the harness that session runs on.

``GET /api/models`` answers for the configured backend (``agent.acp_backend``),
and every picker read that one list. A session can run on another harness: a
crewmate DM thread routes through ``agent.member_acp_backend``, and a live
session keeps the harness it started on after the default changes. With the
default on kiro-cli and the member route on claude, a crewmate's thread ran Claude
Code while its picker offered kiro-cli's credit-priced catalog, ticked a kiro id
the thread was not running, and greyed out the Claude model it was running.

``selection-capabilities`` (the composer) and ``resolved-model`` (the crew
editor) now name the backend whose list applies when it is not the configured
one, and ``GET /api/models?backend=`` serves it.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from chat_test_helpers import pin_harness_choice

from kiro_crew.acp.engine_fallback import ModelFallbackNotice
from kiro_crew.acp.session_handle import AcpSessionHandle
from kiro_crew.acp.session_provider import AcpSessionProvider
from kiro_crew.acp_backends import effort_config_option_id
from kiro_crew.dashboard import chat_handlers
from kiro_crew.dashboard.chat_handlers import api_chat_slot_selection_capabilities
from kiro_crew.dashboard.handlers import agents
from kiro_crew.dashboard.state import DashboardState, _ChatSlot
from kiro_crew.providers.acp import AcpProvider

# ── GET /api/models?backend= ──


def _models_app(monkeypatch, *, configured: str) -> web.Application:
    monkeypatch.setattr(
        agents.KiroCrewConfig,
        "load",
        staticmethod(
            lambda: SimpleNamespace(agent=SimpleNamespace(acp_backend=configured, model=""))
        ),
    )

    async def _never_spawn(*_a, **_k):  # pragma: no cover - reaching it is the failure
        raise AssertionError("a claude list must not spawn kiro-cli --list-models")

    monkeypatch.setattr(agents, "reject_if_kiro_unverified", _never_spawn)
    app = web.Application()
    app["state"] = SimpleNamespace(sessions=SimpleNamespace(active_providers=lambda: []))
    app.router.add_get("/api/models", agents.api_models)
    return app


@pytest.mark.asyncio
async def test_backend_param_serves_that_backends_list_under_a_kiro_default(monkeypatch):
    claude_rows = [{"model_name": "auto"}, {"model_name": "global.anthropic.claude-opus-5-5[1m]"}]
    monkeypatch.setattr(agents, "_cc_models", lambda _request, configured_default="": claude_rows)
    async with TestClient(TestServer(_models_app(monkeypatch, configured=""))) as client:
        resp = await client.get("/api/models", params={"backend": "claude"})
        body = await resp.json()

    assert resp.status == 200
    # The [1m] row is one the wake judge's pin refuses at save, so the list marks it.
    assert body == [
        {"model_name": "auto"},
        {"model_name": "global.anthropic.claude-opus-5-5[1m]", "judge_pinnable": False},
    ]


@pytest.mark.asyncio
async def test_backend_param_refuses_a_backend_this_build_cannot_select(monkeypatch):
    async with TestClient(TestServer(_models_app(monkeypatch, configured=""))) as client:
        resp = await client.get("/api/models", params={"backend": "../claude"})
        body = await resp.json()

    assert resp.status == 400
    assert body["code"] == "invalid_acp_backend"


@pytest.mark.parametrize(
    ("configured", "requested", "bundle_list"),
    [("claude", "kas", True), ("kas", "kiro", True)],
)
@pytest.mark.asyncio
async def test_backend_param_takes_the_bundle_route_of_the_requested_backend(
    monkeypatch, configured, requested, bundle_list
):
    """The KAS bundle route is decided for the backend the list is FOR: a kas session
    under a claude default runs the bundle, and so does a stored kiro-cli pick, which runs
    on KAS."""
    monkeypatch.setattr(
        agents.KiroCrewConfig,
        "load",
        staticmethod(
            lambda: SimpleNamespace(
                agent=SimpleNamespace(acp_backend=configured, kas_bundle=True, model="")
            )
        ),
    )

    async def _bundle(_request):
        return web.json_response(["bundle"])

    async def _kiro_cli_gate(*_a, **_k):
        return web.json_response(["kiro-cli"])

    monkeypatch.setattr(agents, "api_models_kas_bundle", _bundle)
    monkeypatch.setattr(agents, "reject_if_kiro_unverified", _kiro_cli_gate)
    app = web.Application()
    app.router.add_get("/api/models", agents.api_models)
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/api/models", params={"backend": requested})
        body = await resp.json()

    assert body == (["bundle"] if bundle_list else ["kiro-cli"])


# ── selection-capabilities: which backend's list the composer reads ──


def _caps_app(state: DashboardState) -> web.Application:
    app = web.Application()
    app["state"] = state
    app.router.add_get(
        "/api/chat/slots/{slot}/selection-capabilities", api_chat_slot_selection_capabilities
    )
    return app


def _state(slot: _ChatSlot, provider: object = None) -> DashboardState:
    state = MagicMock(spec=DashboardState)
    state._slots = {slot.key: slot}
    state.sessions = MagicMock()
    state.sessions.reset = AsyncMock()
    state.sessions.get_provider = MagicMock(return_value=provider)
    return state


def _config(monkeypatch, *, default: str, member: str) -> None:
    monkeypatch.setattr(
        chat_handlers.KiroCrewConfig,
        "load",
        lambda: SimpleNamespace(
            agent=SimpleNamespace(acp_backend=default, member_acp_backend=member), agents={}
        ),
    )
    monkeypatch.setattr(chat_handlers, "resolve_effective_model", lambda _cfg, _agent, **_k: "")


async def _caps(state: DashboardState, slot: str) -> dict:
    async with TestClient(TestServer(_caps_app(state))) as client:
        resp = await client.get(f"/api/chat/slots/{slot}/selection-capabilities")
        assert resp.status == 200
        return await resp.json()


@pytest.mark.asyncio
async def test_a_cold_claude_member_thread_names_claudes_list(monkeypatch):
    """The reported case: crew slots are never eager-spawned, so the thread is cold."""
    _config(monkeypatch, default="", member="claude")

    data = await _caps(_state(_ChatSlot("member-helper")), "member-helper")

    assert data["models_backend"] == "claude"


@pytest.mark.asyncio
async def test_a_live_claude_session_names_claudes_list_under_a_kiro_default(monkeypatch):
    _config(monkeypatch, default="", member="kas")
    provider = MagicMock(spec=AcpProvider)
    provider.capabilities = SimpleNamespace(backend="claude")
    provider.supports_effort.return_value = False
    provider.ultracode_enabled.return_value = None
    provider.fast_mode_enabled.return_value = None
    provider.auto_mode_enabled.return_value = None

    data = await _caps(_state(_ChatSlot("test"), provider), "test")

    assert data["models_backend"] == "claude"


@pytest.mark.asyncio
async def test_a_kas_thread_keeps_the_configured_kiro_list(monkeypatch):
    """kas and kiro-cli read one catalog: a second copy would lose the last-good cache."""
    _config(monkeypatch, default="", member="kas")

    data = await _caps(_state(_ChatSlot("member-helper")), "member-helper")

    assert "models_backend" not in data


# ── resolved-model: which backend's list the crew editor reads ──


@pytest.fixture()
def crew():
    """One stored crew, through the real config API (the conftest redirects the home)."""
    from kiro_crew.config.loader import KiroCrewAgentConfig, KiroCrewConfig

    cfg = KiroCrewConfig.load()
    cfg.agents["writer"] = KiroCrewAgentConfig(
        kiro_agent="kirocrew", workspace="default", memory_store="default"
    )
    cfg.save()
    return "writer"


async def _resolved(crew_name: str, *, default: str, member: str, state: object = None) -> dict:
    from kiro_crew.config.loader import KiroCrewConfig
    from kiro_crew.dashboard.handlers import api_kirocrew_agent_resolved_model

    cfg = KiroCrewConfig.load()
    cfg.save()
    # save() keeps the harness fields as stored, so the choice goes on disk.
    pin_harness_choice(acp_backend=default, member_acp_backend=member)
    app = web.Application()
    app["state"] = state
    app.router.add_get("/api/agents/resolved-model", api_kirocrew_agent_resolved_model)
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/api/agents/resolved-model", params={"agent": crew_name})
        assert resp.status == 200
        return json.loads(await resp.text())


@pytest.mark.asyncio
async def test_the_crew_editor_reads_the_list_its_pin_is_judged_by(crew):
    """A crew's pin is judged by the member route's catalog (``_pin_entitlement_backend``)."""
    body = await _resolved(crew, default="", member="claude")

    assert body["models_backend"] == "claude"


@pytest.mark.asyncio
@pytest.mark.parametrize(("owner", "listed"), [(True, "claude"), (False, None)])
async def test_the_crew_editor_reads_the_list_of_the_crews_own_harness_pin(
    crew, monkeypatch, owner, listed
):
    """A crewmate that pins a harness runs there, so that harness's list is the one offered;
    the pin is the owner's to read, so another caller gets the member route's answer."""
    from kiro_crew.config.loader import KiroCrewConfig
    from kiro_crew.crewmate_harness import CrewBackendPin

    monkeypatch.setattr(CrewBackendPin, "resolve", lambda self: self.stored)
    monkeypatch.setattr(
        "kiro_crew.dashboard.handlers.source_providers.is_owner_dashboard_request",
        lambda _request: owner,
    )
    cfg = KiroCrewConfig.load()
    cfg.agents[crew].acp_backend = "claude"
    cfg.save()

    body = await _resolved(crew, default="", member="kas")

    assert body.get("models_backend") == listed


@pytest.mark.asyncio
async def test_the_crew_editor_keeps_the_configured_list_on_one_namespace(crew):
    body = await _resolved(crew, default="", member="kas")

    assert "models_backend" not in body


def _claude_session(*advertised: str) -> SimpleNamespace:
    return SimpleNamespace(
        client=SimpleNamespace(backend="claude"),
        available_models=lambda: [{"modelId": m} for m in advertised],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("live", "served"),
    [
        # The pin keeps the kiro-cli spelling; the gateway sends Claude Code's own id for it.
        (
            [_claude_session("claude-opus-5-5", "global.anthropic.claude-opus-5-5[1m]")],
            "global.anthropic.claude-opus-5-5[1m]",
        ),
        ([_claude_session("claude-sonnet-5-5")], ""),
        # No session has advertised a list: nothing says the pin is not offered.
        ([], None),
    ],
    ids=["served-as-another-id", "not-offered", "unknown"],
)
async def test_the_crew_editor_learns_what_the_harness_serves_its_pin_as(crew, live, served):
    from kiro_crew.config.loader import KiroCrewConfig

    cfg = KiroCrewConfig.load()
    cfg.agents[crew].model = "claude-opus-5.5"
    cfg.save()
    state = SimpleNamespace(sessions=SimpleNamespace(active_providers=lambda: live))

    body = await _resolved(crew, default="", member="claude", state=state)

    assert body.get("pin_served_as") == served


# ── resolved-model: the saved defaults that the harness in use does not offer ──

_OPUS, _SONNET, _GPT = "claude-opus-5.5", "claude-sonnet-5.5", "gpt-5.5"
_LISTS = {
    "acp": ["auto", _OPUS, _SONNET],
    "claude_code": ["default", "claude-opus-5-5"],
    "codex": [f"{_GPT}[medium]", f"{_GPT}[high]"],
}


def _session(tmp_path, backend: str, runs: str, *levels: str) -> AcpProvider:
    """An open chat as *backend* reported it: the model it runs and the levels offered."""
    provider = AcpProvider(acp_backend=backend, work_dir=tmp_path)
    client = provider._client
    served = [{"modelId": "auto"}, {"modelId": runs}]
    client._capture_available_models(
        {"models": {"currentModelId": runs, "availableModels": served}}
    )
    effort = {"id": effort_config_option_id(backend), "options": [{"value": v} for v in levels]}
    client._acp_config_options = [effort]
    client._sync_effort_levels()
    return provider


async def _told(crew, monkeypatch, harness: str, model: str, effort: str, *chats) -> dict:
    """What Settings learns about the saved *model* and *effort* while *chats* are open."""
    from kiro_crew.config.loader import KiroCrewConfig

    cfg = KiroCrewConfig.load()
    cfg.agent.model, cfg.agent.reasoning_effort = model, effort
    cfg.save()
    monkeypatch.setattr(chat_handlers.model_registry, "_ADVERTISED_MODELS", _LISTS)
    state = SimpleNamespace(sessions=SimpleNamespace(active_providers=lambda: list(chats)))

    body = await _resolved(crew, default=harness, member=harness, state=state)

    saved = KiroCrewConfig.load().agent
    assert (saved.model, saved.reasoning_effort) == (model, effort)
    return {key: value for key, value in body.items() if key.startswith("default_")}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("harness", "model", "effort", "live", "not_offered"),
    [
        pytest.param("claude", _OPUS, "max", None, None, id="served-under-another-id"),
        pytest.param("codex", _OPUS, "max", None, "model", id="only-another-harness-has-it"),
        pytest.param("strands", _OPUS, "max", None, "model", id="its-own-model-setting-runs"),
        pytest.param("kas", "my-model", "max", None, None, id="nobody-lists-it"),
        pytest.param("kas", "my-model", "max", (_SONNET,), "model", id="its-own-list-lacks-it"),
        pytest.param("kas", "my-model", "max", ("auto",), None, id="its-list-is-not-in-yet"),
        pytest.param("goose", _OPUS, "max", None, None, id="its-list-is-not-known"),
        pytest.param(
            "claude", "my-model", "max", ("claude-opus-5-5",), None, id="only-the-adapter-judges-it"
        ),
        pytest.param("codex", "auto", "max", None, None, id="auto"),
        pytest.param(
            "kas", _SONNET, "max", (_SONNET, "low", "high"), "effort", id="a-level-it-lacks"
        ),
        pytest.param("kas", _SONNET, "high", (_SONNET, "low", "high"), None, id="a-level-it-has"),
        pytest.param("kas", _SONNET, "", (_SONNET, "low", "high"), None, id="no-level-saved"),
        pytest.param("goose", "m", "max", ("other", "low"), None, id="no-open-chat-on-that-model"),
        pytest.param("codex", _GPT, "max", (_GPT, "low", "high"), "effort", id="codex-steps-down"),
        pytest.param(
            "claude", _OPUS, "max", ("claude-opus-5-5", "high"), "effort", id="claude-steps-down"
        ),
        pytest.param("goose", "m", "max", ("m", "low", "high"), "effort", id="goose-keeps-its-own"),
        pytest.param("pi", "m", "max", ("m", "low", "xhigh"), None, id="pi-runs-it-as-xhigh"),
        pytest.param("goose", "m", "max", ("m", "off"), None, id="takes-no-level"),
        pytest.param(
            "claude", _OPUS, "max", ("claude-opus-5-5",), None, id="its-levels-are-not-in-yet"
        ),
    ],
)
async def test_settings_learns_which_saved_default_the_harness_does_not_offer(
    crew, tmp_path, monkeypatch, harness, model, effort, live, not_offered
):
    chats = [_session(tmp_path, harness, *live)] if live else []

    told = await _told(crew, monkeypatch, harness, model, effort, *chats)

    saved = {"model": model, "effort": effort}
    assert told == (
        {"default_harness": harness, f"default_{not_offered}_unapplied": saved[not_offered]}
        if not_offered
        else {}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("chat_was", ["reopened", "moved-for-a-turn", "moved-for-good"])
async def test_an_open_chat_is_no_proof_of_what_new_chats_run(
    crew, tmp_path, monkeypatch, chat_was
):
    """It can be an older one or have fallen back, so what it runs is never named."""
    runtime = MagicMock(acp_backend="kas")
    handle = AcpSessionHandle("chat", asyncio.Queue(), runtime)
    # Kiro Agent lists only the model a chat runs when it reopens it.
    listed = [_SONNET] if chat_was == "reopened" else ["auto", _OPUS, _SONNET]
    select = {"type": "select", "id": "model", "currentValue": _SONNET}
    options = [{"value": model_id, "name": model_id} for model_id in listed]
    handle.store_session_config({"configOptions": [{**select, "options": options}]})
    if chat_was != "reopened":
        for_good = chat_was == "moved-for-good"
        notice = ModelFallbackNotice(_SONNET, _OPUS, "refused", promoted=for_good, engine="kas")
        handle._engine_fallback.apply(handle, [notice])
    chat = AcpProvider(acp_backend="kas", work_dir=tmp_path)
    chat._client = AcpSessionProvider(handle, runtime)

    told = await _told(crew, monkeypatch, "kas", _GPT, "max", chat)

    assert told == {"default_harness": "kas", "default_model_unapplied": _GPT}


@pytest.mark.asyncio
async def test_a_level_is_judged_while_the_model_list_is_not_known(crew, tmp_path, monkeypatch):
    """Kiro Agent sends its list apart from the session, and it can stay unread."""
    chat = _session(tmp_path, "kas", _SONNET, "low")
    chat._client._available_models = []

    told = await _told(crew, monkeypatch, "kas", _SONNET, "max", chat)

    assert told == {"default_harness": "kas", "default_effort_unapplied": "max"}


@pytest.mark.asyncio
async def test_a_runs_step_session_does_not_fail_the_answer(crew, tmp_path, monkeypatch):
    """It has no client and reports no effort, and it can serve the saved model."""
    chat = _session(tmp_path, "kas", _SONNET, "max")
    runtime = MagicMock(acp_backend="kas")
    handle = AcpSessionHandle("step", asyncio.Queue(), runtime)
    handle._resolved_model_id = _SONNET
    step = AcpSessionProvider(handle, runtime)

    assert await _told(crew, monkeypatch, "kas", _SONNET, "max", chat, step) == {}
