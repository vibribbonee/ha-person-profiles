"""A next-birthday sensor for everyone with a birthday."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from . import entity_id_for
from .profile import age_on, next_birthday, parse_birthday


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    profiles = entry.runtime_data
    async_add_entities([ResidentsSensor(profiles)])
    async_add_entities(
        NextBirthdaySensor(profiles, person_id)
        for person_id, profile in profiles.by_id.items()
        if parse_birthday(profile.get("birthday"))
    )


class ResidentsSensor(SensorEntity):
    """home while anyone who lives here is home, like a group of the residents.

    Filled automatically: everyone whose profile says they live here, or, with
    nothing set, everyone with a tracked device. A new roommate counts as soon
    as their phone is tracked.
    """

    _attr_name = "Residents"
    _attr_icon = "mdi:home-account"
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["home", "not_home"]

    def __init__(self, profiles) -> None:
        self._profiles = profiles
        self._attr_unique_id = f"{DOMAIN}_residents"

    @property
    def native_value(self) -> str:
        return "home" if self._home() else "not_home"

    def _home(self) -> list[str]:
        states = self._profiles.hass.states
        return [e for e in self._profiles.residents() if (s := states.get(e)) and s.state == "home"]

    @property
    def extra_state_attributes(self) -> dict:
        residents = self._profiles.residents()
        return {"residents": residents, "residents_home": self._home(), "count_home": len(self._home()),
                "count": len(residents)}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._profiles.add_listener(self.async_write_ha_state))
        self.async_on_remove(self._profiles.add_state_listener(self.async_write_ha_state))


class NextBirthdaySensor(SensorEntity):
    """The date of someone's next birthday, with the age they turn."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:cake-variant"
    _attr_should_poll = False

    def __init__(self, profiles, person_id: str) -> None:
        self._profiles = profiles
        self._person_id = person_id
        self._attr_unique_id = f"{DOMAIN}_{person_id}_next_birthday"
        entity_id = entity_id_for(profiles.hass, person_id)
        state = profiles.hass.states.get(entity_id) if entity_id else None
        self._attr_name = f"{state.name if state else person_id.replace('_', ' ').title()} next birthday"

    @property
    def _person(self) -> str | None:
        return entity_id_for(self._profiles.hass, self._person_id)

    def _born(self):
        return parse_birthday(self._profiles.by_id.get(self._person_id, {}).get("birthday"))

    @property
    def available(self) -> bool:
        return self._born() is not None

    @property
    def native_value(self):
        born = self._born()
        return next_birthday(born, self._profiles.today()) if born else None

    @property
    def extra_state_attributes(self) -> dict:
        born = self._born()
        if born is None:
            return {}
        today = self._profiles.today()
        upcoming = next_birthday(born, today)
        return {
            "person": self._person,
            "turns": age_on(born, upcoming),
            "days_until": (upcoming - today).days,
            "is_today": upcoming == today,
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._profiles.add_listener(self.async_write_ha_state))
