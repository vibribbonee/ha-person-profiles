"""Everyone's birthdays as a calendar, for reminders and the calendar card."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .profile import age_on, next_birthday, parse_birthday


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([BirthdayCalendar(entry.runtime_data)])


class BirthdayCalendar(CalendarEntity):
    """All-day events on each person's birthday."""

    _attr_name = "Birthdays"
    _attr_icon = "mdi:cake-variant"
    _attr_should_poll = False

    def __init__(self, profiles) -> None:
        self._profiles = profiles
        self._attr_unique_id = f"{DOMAIN}_birthdays"

    def _event(self, person: str, born: date, day: date) -> CalendarEvent:
        state = self._profiles.hass.states.get(person)
        name = self._profiles.people.get(person, {}).get("preferred_name") or (state.name if state else person)
        return CalendarEvent(
            start=day, end=day + timedelta(days=1),
            summary=f"{name}'s birthday ({age_on(born, day)})",
            description=person,
        )

    def _birthdays(self):
        for person, profile in self._profiles.people.items():
            if born := parse_birthday(profile.get("birthday")):
                yield person, born

    @property
    def event(self) -> CalendarEvent | None:
        today = self._profiles.today()
        upcoming = [(next_birthday(born, today), person, born) for person, born in self._birthdays()]
        if not upcoming:
            return None
        day, person, born = min(upcoming)
        return self._event(person, born, day)

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime):
        events = []
        for person, born in self._birthdays():
            for year in range(start_date.year, end_date.year + 1):
                day = next_birthday(born, date(year, 1, 1))
                if day.year == year and start_date.date() <= day < end_date.date() + timedelta(days=1) and day >= born:
                    events.append(self._event(person, born, day))
        return sorted(events, key=lambda event: event.start)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._profiles.add_listener(self.async_write_ha_state))
