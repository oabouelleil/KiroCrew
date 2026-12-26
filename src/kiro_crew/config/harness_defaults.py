"""``agent.harness_defaults``: each harness's own default model and reasoning effort.

``agent.model`` and ``agent.reasoning_effort`` are always the defaults of the harness in
use (``agent.acp_backend``). This map remembers every harness's pair, so a switch brings
back what was picked there instead of leaving one pick to be overwritten by the next::

    "harness_defaults": {
      "in_use": "claude",
      "kas": {"model": "claude-opus-5.5", "reasoning_effort": "high"},
      "claude": {"model": "claude-opus-5-6[1m]", "reasoning_effort": "max"}
    }

``in_use`` names the harness the two defaults were last saved for. It is how a change made
outside :func:`save_default` (a hand edit, a version that does not know this map) is told
apart. A field missing from an entry is Auto, or the model's own level. No map means one
harness: nothing here then changes what is stored or what runs.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from kiro_crew import model_registry, model_scope
from kiro_crew.agent_sdk.backends import (
    ACP_BACKEND_KAS,
    DEFAULT_ACP_BACKEND,
    STORED_BACKEND_KIRO,
    backend_from_stored,
    selectable_backends,
)
from kiro_crew.agent_sdk.capabilities import capabilities_for
from kiro_crew.config.loader_document import (
    ConfigReadError,
    ConfigWriteRefused,
    _raw_agent_section,
    update_config_locked,
)
from kiro_crew.config.loader_locations import config_local_path
from kiro_crew.config.paths import config_dir
from kiro_crew.config.sections import DEFAULT_MODEL, coerce_effort, normalize_agent_model

if TYPE_CHECKING:
    from kiro_crew.config.loader_config import KiroCrewConfig

logger = logging.getLogger("kiro_crew.config.loader")

KEY = "harness_defaults"
IN_USE = "in_use"

#: The settings a writer of ``config.json`` sets through :func:`save_default`.
SAVED_PATHS = ("agent.acp_backend", "agent.model", "agent.reasoning_effort")


def _overlay() -> dict[str, Any]:
    """The agent section of ``config.local.json``, whose values win over ``config.json``."""
    return _raw_agent_section(config_local_path()) or {}


def _default_harness(agent: dict[str, Any]) -> str:
    """The default harness while ``config.json`` holds *agent*.

    Not checked against the registry: a command-line process may not know a harness an
    edition adds, and must not file its default under another one.
    """
    stored = backend_from_stored({**agent, **_overlay()}.get("acp_backend"))
    return stored if isinstance(stored, str) else DEFAULT_ACP_BACKEND


def _pair(source: dict[str, Any]) -> dict[str, str]:
    """The model and effort *source*, the agent section or one entry, holds."""
    return {
        "model": normalize_agent_model(source.get("model")) or DEFAULT_MODEL,
        "reasoning_effort": coerce_effort(source.get("reasoning_effort")),
    }


def _entries(agent: dict[str, Any]) -> dict[str, Any]:
    """A copy of the map in *agent*, empty when it holds none (or no object)."""
    stored = agent.get(KEY)
    return dict(stored) if isinstance(stored, dict) else {}


def entry_for(entries: dict[str, Any], harness: str) -> dict[str, str] | None:
    """The pair *entries* remembers for *harness*, or ``None``. ``kiro`` reads as ``kas``."""
    entry = entries.get(harness)
    if entry is None and harness == ACP_BACKEND_KAS:
        entry = entries.get(STORED_BACKEND_KIRO)
    return _pair(entry) if isinstance(entry, dict) else None


def _remember(entries: dict[str, Any], harness: str, defaults: dict[str, str]) -> None:
    """Set *harness*'s pair in *entries*, keeping a field a later version put there."""
    entry = entries.get(harness)
    entries[harness] = {**(entry if isinstance(entry, dict) else {}), **defaults}


def _serves(harness: str, model: str) -> bool:
    """False only when *harness* is known not to list *model* and another one lists it."""
    return model_scope.pin_applies(model, capabilities_for(harness).model_id_namespace)


def settle(agent: dict[str, Any], in_use: str) -> None:
    """In place: make *agent*'s two defaults those of *in_use*, the default harness now.

    The map says whose pair *agent* holds. Without a map nothing changes.
    """
    entries, now = _entries(agent), _pair(agent)
    if not entries:
        return
    last = entries.get(IN_USE)
    left = entry_for(entries, last) if isinstance(last, str) else None
    # A new model that *in_use* does not serve was picked for another harness by a
    # version without the map, so it must not replace the pick remembered here.
    if left is None or (now["model"] != left["model"] and not _serves(in_use, now["model"])):
        left = now
        if isinstance(last, str) and _serves(last, now["model"]):
            _remember(entries, last, now)
    # A value unchanged since the last harness is that harness's; a new one is for this.
    own = entry_for(entries, in_use) or now
    mine = {field: own[field] if now[field] == left[field] else now[field] for field in now}
    if mine != now:
        agent.update(mine)
    _remember(entries, in_use, mine)
    entries[IN_USE] = in_use
    agent[KEY] = entries


def _switch(agent: dict[str, Any], before: str, after: str, left: dict[str, str]) -> None:
    """In place: the default harness went from *before*, whose pair was *left*, to *after*."""
    # Imported here: only a first switch asks, and the module loads the setup flow.
    from kiro_crew.kiro_prerequisite import _established_installation

    if after == before:
        return
    entries = _entries(agent)
    # An untouched Auto is worth remembering too, once somebody ran on it. In first-run
    # setup nobody has, so picking the one harness starts no map.
    if entries or left != _pair({}) or _established_installation(config_dir()):
        _remember(entries, before, left)
        agent[KEY] = {**entries, IN_USE: before}
        settle(agent, after)


def _keep_older_pick(agent: dict[str, Any], in_use: str) -> None:
    """In place: remember a pick *in_use* cannot run before a pick made there replaces it.

    For a config from before the map, whose harness was switched while the two values were
    shared. Every harness that lists the model keeps it, as each would run it now. One that
    never sent its model list was never used here, so the model cannot be its pick: with
    one harness, this starts no map.
    """
    older = _pair(agent)
    if _entries(agent) or _serves(in_use, older["model"]):
        return
    namespace = capabilities_for(in_use).model_id_namespace
    owners = [
        owner
        for owner in model_scope.foreign_namespaces(older["model"], namespace)
        if model_registry.advertised_models(owner)
    ]
    entries = {
        harness: dict(older)
        for harness in sorted(selectable_backends())
        if capabilities_for(harness).model_id_namespace in owners
    }
    if entries:
        agent[KEY] = {IN_USE: in_use, **entries}


def save_default(
    data: dict[str, Any], path: str, value: object, *, harness: str | None = None
) -> None:
    """In place: set *path*, one of :data:`SAVED_PATHS`, in *data*, the raw ``config.json``.

    *harness* is the one a model or effort was picked for, where the person was shown it.
    A pick for another harness than the default one goes to that harness's own entry.
    """
    agent = data.setdefault("agent", {})
    if not isinstance(agent, dict):
        raise ValueError("config section 'agent' is not an object")
    field = path.partition(".")[2]
    before = _default_harness(agent)
    settle(agent, before)
    left = _pair(agent)
    if field == "acp_backend":
        agent[field] = value
        _switch(agent, before, _default_harness(agent), left)
        return
    target = harness or before
    if target == before:
        _keep_older_pick(agent, before)
        agent[field] = value
    entries = _entries(agent)
    if entries or target != before:
        entries = entries or {IN_USE: before, before: left}
        _remember(entries, target, _pair({**(entry_for(entries, target) or left), field: value}))
        agent[KEY] = entries


def _settle_edited(agent: dict[str, Any], before: str, after: str, left: dict[str, str]) -> None:
    """In place: :func:`_switch` for an *agent* that was edited, not saved field by field."""
    entries, now = _entries(agent), _pair(agent)
    if not entries:
        _switch(agent, before, after, left)
        return
    last = entry_for(entries, str(entries.get(IN_USE)))
    if last != now or entry_for(entries, before) is None:
        # Not Crew's own save. The map may also miss an earlier edit, made while the
        # gateway was stopped, so the pair from before goes to its harness first. A value
        # that edit left there from another harness is not a pick made now.
        agent.update({field: left[field] for field in now if last and now[field] == last[field]})
        _remember(entries, before, left)
        agent[KEY] = {**entries, IN_USE: before}
    settle(agent, after)


def settle_edit(before: dict[str, Any], after: dict[str, Any]) -> None:
    """In place: settle *after*, a raw ``config.json`` edited as a whole from *before*."""
    was, agent = before.get("agent"), after.get("agent")
    if isinstance(was, dict) and isinstance(agent, dict):
        was = dict(was)
        harness = _default_harness(was)
        settle(was, harness)
        _settle_edited(agent, harness, _default_harness(agent), _pair(was))


def settle_outside_edit(old: KiroCrewConfig, new: KiroCrewConfig) -> None:
    """Record in ``config.json`` a change of :data:`SAVED_PATHS` made outside Kiro Crew.

    For the running gateway: *old* knows the pair from before, which the file no longer
    holds. Writes nothing once the map says the same, as after every save of Crew's own.
    A file that cannot be written now keeps the edit.
    """
    if old._base_unreadable or old._overlay_unreadable:
        return  # *old* is the built-in defaults, not what anybody had

    def _settle(data: dict) -> dict | None:
        stored = data.get("agent")
        if not isinstance(stored, dict):
            return None
        agent = dict(stored)
        if not _entries(agent) and old.agent.harness_defaults:
            # The editor still held a copy of the file from before the map.
            agent[KEY] = dict(old.agent.harness_defaults)
        left = _pair({"model": old.agent.model, "reasoning_effort": old.agent.reasoning_effort})
        # What the overlay sets hides the file's own value, so *old* cannot tell it.
        left.update({f: v for f, v in _pair(agent).items() if f in _overlay()})
        _settle_edited(agent, old.agent.acp_backend, new.agent.acp_backend, left)
        return None if agent == stored else {**data, "agent": agent}

    try:
        update_config_locked(mutate=_settle)
    except (ConfigReadError, ConfigWriteRefused, OSError) as exc:
        logger.warning("Could not note whose default model the edited config holds: %s", exc)
