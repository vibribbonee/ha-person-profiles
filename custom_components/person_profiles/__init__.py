"""Person Profiles: pronouns, birthdays, contacts and more, on each person."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_CORE_CONFIG_UPDATE, EVENT_STATE_CHANGED, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.core_config import DATA_CUSTOMIZE
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_change, async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CONF_PEOPLE, DOMAIN
from .profile import shared_attributes
from .services import async_register_services

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
RELOAD_SERVICES = {"reload_core_config", "reload_all"}


class ProfileCustomize:
    """Home Assistant's customize lookup, plus each person's shared profile.

    Every entity merges ``hass.data[DATA_CUSTOMIZE].get(entity_id)`` into its
    attributes when it writes its state. Wrapping that lookup (rather than
    changing it) adds profile fields to person entities and leaves everything
    else, including YAML customize, exactly as it was.
    """

    def __init__(self, inner, profiles: "Profiles") -> None:
        self.inner = inner
        self._profiles = profiles

    def get(self, entity_id: str) -> dict:
        base = self.inner.get(entity_id) if self.inner is not None else {}
        extra = self._profiles.attributes.get(entity_id)
        return {**base, **extra} if extra else base


class Profiles:
    """The profiles of one config entry and the attributes they publish."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.attributes: dict[str, dict] = {}
        self._listeners: set = set()
        self._state_listeners: set = set()

    @property
    def by_id(self) -> dict[str, dict]:
        """Profiles keyed by each person's stable ID (survives renaming)."""
        return dict(self.entry.options.get(CONF_PEOPLE, {}))

    @property
    def people(self) -> dict[str, dict]:
        """Profiles keyed by each person's current entity ID."""
        result = {}
        for person_id, profile in self.by_id.items():
            if entity_id := entity_id_for(self.hass, person_id):
                result[entity_id] = profile
        return result

    def lives_here(self, entity_id: str) -> bool:
        """Set in the profile; otherwise anyone with a tracked device lives here."""
        profile = self.people.get(entity_id, {})
        if "lives_here" in profile:
            return bool(profile["lives_here"])
        state = self.hass.states.get(entity_id)
        return bool(state and state.attributes.get("device_trackers"))

    def residents(self) -> list[str]:
        return sorted(state.entity_id for state in self.hass.states.async_all("person")
                      if self.lives_here(state.entity_id))

    def add_listener(self, listener):
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    def add_state_listener(self, listener):
        """Called whenever any person's state (home/away) changes."""
        self._state_listeners.add(listener)
        return lambda: self._state_listeners.discard(listener)

    @callback
    def install(self) -> None:
        current = self.hass.data.get(DATA_CUSTOMIZE)
        if not isinstance(current, ProfileCustomize):
            self.hass.data[DATA_CUSTOMIZE] = ProfileCustomize(current, self)

    @callback
    def uninstall(self) -> None:
        current = self.hass.data.get(DATA_CUSTOMIZE)
        if isinstance(current, ProfileCustomize):
            if current.inner is None:
                # There was no customize lookup before; leave none behind
                # rather than one every entity would fail to call.
                self.hass.data.pop(DATA_CUSTOMIZE, None)
            else:
                self.hass.data[DATA_CUSTOMIZE] = current.inner
        previous = list(self.attributes)
        self.attributes = {}
        self._rewrite(previous)

    @callback
    def refresh(self, *_args) -> None:
        """Recompute attributes (ages change at midnight) and rewrite people."""
        today = dt_util.now().date()
        previous = set(self.attributes)
        self.attributes = {
            entity_id: {**shared_attributes(profile, today), "lives_here": self.lives_here(entity_id)}
            for entity_id, profile in self.people.items()
        }
        self._rewrite(previous | set(self.attributes))
        for listener in list(self._listeners):
            listener()

    @callback
    def _rewrite(self, entity_ids) -> None:
        component = self.hass.data.get("entity_components", {}).get("person")
        for entity_id in entity_ids:
            entity = component.get_entity(entity_id) if component else None
            if entity is not None and entity.hass is not None:
                entity.async_write_ha_state()

    def today(self) -> date:
        return dt_util.now().date()


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async_register_services(hass)
    return True


def entity_id_for(hass: HomeAssistant, person_id: str) -> str | None:
    """The current entity ID of the person with this stable ID."""
    return er.async_get(hass).async_get_entity_id("person", "person", person_id)


def person_id_for(hass: HomeAssistant, entity_id: str) -> str | None:
    """The stable ID behind a person entity, which does not change on rename."""
    entry = er.async_get(hass).async_get(entity_id)
    return entry.unique_id if entry is not None and entry.platform == "person" else None


@callback
def _migrate_to_person_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """0.1.x stored profiles by entity ID; move them to stable person IDs."""
    people = dict(entry.options.get(CONF_PEOPLE, {}))
    if not any("." in key for key in people):
        return
    migrated, registry = {}, er.async_get(hass)
    for key, profile in people.items():
        person_id = person_id_for(hass, key) if "." in key else key
        if person_id is None:
            migrated[key] = profile  # person not loaded yet; try again next start
            continue
        migrated[person_id] = profile
        old = registry.async_get_entity_id("sensor", DOMAIN, f"{DOMAIN}_{key}_next_birthday")
        if old:
            registry.async_update_entity(old, new_unique_id=f"{DOMAIN}_{person_id}_next_birthday")
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_PEOPLE: migrated})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    _migrate_to_person_ids(hass, entry)
    profiles = Profiles(hass, entry)
    entry.runtime_data = profiles
    profiles.install()

    @callback
    def _ensure_installed(*_args) -> None:
        """Wrap the customize lookup again if Home Assistant replaced it."""
        if not isinstance(hass.data.get(DATA_CUSTOMIZE), ProfileCustomize):
            profiles.install()
            profiles.refresh()

    @callback
    def _service_called(event: Event) -> None:
        # Reloading the core config builds a new customize lookup after the
        # reload starts (and after EVENT_CORE_CONFIG_UPDATE), so check again
        # once it has finished.
        if event.data.get("domain") == "homeassistant" and event.data.get("service") in RELOAD_SERVICES:
            for delay in (1, 5):
                entry.async_on_unload(async_call_later(hass, delay, _ensure_installed))

    entry.async_on_unload(hass.bus.async_listen(EVENT_CALL_SERVICE, _service_called))
    entry.async_on_unload(hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, lambda _e: async_call_later(hass, 1, _ensure_installed)))
    # A safety net for anything else that replaces it.
    entry.async_on_unload(async_track_time_interval(hass, _ensure_installed, timedelta(minutes=1)))
    entry.async_on_unload(async_track_time_change(hass, profiles.refresh, hour=0, minute=0, second=5))

    @callback
    def _registry_updated(event: Event) -> None:
        # A renamed person keeps their profile: write it to the new entity ID.
        if str(event.data.get("entity_id", "")).startswith("person.") or str(
            event.data.get("old_entity_id", "")
        ).startswith("person."):
            profiles.refresh()

    entry.async_on_unload(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _registry_updated))

    @callback
    def _person_changed(event: Event) -> None:
        for listener in list(profiles._state_listeners):
            listener()

    @callback
    def _is_person(event_data) -> bool:
        return str(event_data.get("entity_id", "")).startswith("person.")

    entry.async_on_unload(hass.bus.async_listen(EVENT_STATE_CHANGED, _person_changed, event_filter=_is_person))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(profiles.uninstall)
    profiles.refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    profiles: Profiles = entry.runtime_data
    known = set(profiles.attributes)
    profiles.refresh()
    if set(profiles.people) != known:
        # A person was added or removed: their birthday sensor comes or goes.
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
