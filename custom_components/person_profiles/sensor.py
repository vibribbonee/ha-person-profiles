"""A next-birthday sensor for everyone with a birthday."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .profile import age_on, next_birthday, parse_birthday


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    profiles = entry.runtime_data
    async_add_entities(
        NextBirthdaySensor(profiles, entity_id)
        for entity_id, profile in profiles.people.items()
        if parse_birthday(profile.get("birthday"))
    )


class NextBirthdaySensor(SensorEntity):
    """The date of someone's next birthday, with the age they turn."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:cake-variant"
    _attr_should_poll = False

    def __init__(self, profiles, person: str) -> None:
        self._profiles = profiles
        self._person = person
        self._attr_unique_id = f"{DOMAIN}_{person}_next_birthday"
        state = profiles.hass.states.get(person)
        name = state.name if state else person.split(".", 1)[1].replace("_", " ").title()
        self._attr_name = f"{name} next birthday"

    def _born(self):
        return parse_birthday(self._profiles.people.get(self._person, {}).get("birthday"))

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
