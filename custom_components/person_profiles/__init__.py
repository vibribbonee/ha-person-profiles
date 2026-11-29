"""Person Profiles: pronouns, birthdays, contacts and more, on each person."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_CORE_CONFIG_UPDATE, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.core_config import DATA_CUSTOMIZE
from homeassistant.helpers import config_validation as cv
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

    @property
    def people(self) -> dict[str, dict]:
        return dict(self.entry.options.get(CONF_PEOPLE, {}))

    def add_listener(self, listener):
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def install(self) -> None:
        current = self.hass.data.get(DATA_CUSTOMIZE)
        if not isinstance(current, ProfileCustomize):
            self.hass.data[DATA_CUSTOMIZE] = ProfileCustomize(current, self)

    @callback
    def uninstall(self) -> None:
        current = self.hass.data.get(DATA_CUSTOMIZE)
        if isinstance(current, ProfileCustomize):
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
            entity_id: shared_attributes(profile, today)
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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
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
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(profiles.uninstall)
    profiles.refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    profiles: Profiles = entry.runtime_data
    known = set(profiles.attributes)
    profiles.refresh()
    if set(entry.options.get(CONF_PEOPLE, {})) != known:
        # A person was added or removed: their birthday sensor comes or goes.
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
