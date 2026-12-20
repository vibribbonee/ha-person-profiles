"""Set up once; then edit each person's profile from Configure."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import CONF_PEOPLE, DOMAIN
from .profile import DEFAULT_SHARED, DIETS, NEVER_SHARED, PRONOUN_SETS, SECTIONS, import_from_attributes

_TEXT = selector.TextSelector()
_MULTILINE = selector.TextSelector(selector.TextSelectorConfig(multiline=True))
_SHAREABLE = [name for name in SECTIONS if name not in NEVER_SHARED]


def _opt(key: str, current: dict):
    """Optional field showing the saved value; an empty field is simply left out."""
    value = current.get(key)
    if isinstance(value, list):
        value = ", ".join(value) if key != "diet" else value
    return vol.Optional(key, description={"suggested_value": value} if value not in (None, "", []) else None)


def _profile_schema(current: dict, lives_here_default: bool) -> vol.Schema:
    identity = vol.Schema({
        vol.Required("lives_here", default=bool(current.get("lives_here", lives_here_default))):
            selector.BooleanSelector(),
        _opt("preferred_name", current): _TEXT,
        _opt("nicknames", current): _TEXT,
        _opt("pronouns", current): selector.SelectSelector(selector.SelectSelectorConfig(
            options=[*PRONOUN_SETS, "any", "custom"], translation_key="pronouns", custom_value=False,
        )),
        _opt("gender", current): _TEXT,
        _opt("birthday", current): selector.DateSelector(),
        _opt("languages", current): _TEXT,
    })
    # Only for Custom; folded away for the ready-made sets so nobody thinks they must fill them in.
    custom_pronouns = vol.Schema({
        _opt("pronoun_subject", current): _TEXT,
        _opt("pronoun_object", current): _TEXT,
        _opt("pronoun_possessive", current): _TEXT,
        _opt("pronoun_possessive_pronoun", current): _TEXT,
        _opt("pronoun_reflexive", current): _TEXT,
    })
    contact = vol.Schema({
        _opt("telegram_username", current): _TEXT,
        _opt("telegram_chat_id", current): _TEXT,
        _opt("discord_username", current): _TEXT,
        _opt("signal", current): _TEXT,
        _opt("matrix", current): _TEXT,
        _opt("email", current): _TEXT,
        _opt("notify_entity", current): selector.EntitySelector(selector.EntitySelectorConfig(domain="notify")),
        _opt("preferred_contact", current): selector.SelectSelector(selector.SelectSelectorConfig(
            options=["telegram", "discord", "signal", "matrix", "email", "phone_app"],
            translation_key="preferred_contact",
        )),
    })
    food = vol.Schema({
        _opt("diet", current): selector.SelectSelector(selector.SelectSelectorConfig(
            options=list(DIETS), multiple=True, translation_key="diet",
        )),
        _opt("allergies", current): _TEXT,
        _opt("intolerances", current): _TEXT,
        _opt("dislikes", current): _TEXT,
        _opt("favourite_foods", current): _TEXT,
    })
    home = vol.Schema({
        _opt("preferred_temperature", current): selector.NumberSelector(selector.NumberSelectorConfig(
            min=10, max=30, step=0.5, unit_of_measurement="°C", mode=selector.NumberSelectorMode.BOX,
        )),
        _opt("wake_time", current): selector.TimeSelector(),
        _opt("bedtime", current): selector.TimeSelector(),
        _opt("favourite_artists", current): _TEXT,
        _opt("music_genres", current): _TEXT,
    })
    care = vol.Schema({
        _opt("emergency_contact", current): _TEXT,
        _opt("medical_notes", current): _MULTILINE,
        _opt("accessibility", current): _MULTILINE,
        _opt("notes", current): _MULTILINE,
    })
    sharing = vol.Schema({
        vol.Required("shared_sections", default=list(current.get("shared_sections", DEFAULT_SHARED))):
            selector.SelectSelector(selector.SelectSelectorConfig(
                options=_SHAREABLE, multiple=True, translation_key="shared_sections",
            )),
    })
    return vol.Schema({
        vol.Required("identity"): section(identity, {"collapsed": False}),
        vol.Optional("custom_pronouns", default={}): section(
            custom_pronouns, {"collapsed": current.get("pronouns") != "custom"}),
        vol.Required("contact"): section(contact, {"collapsed": True}),
        vol.Required("food"): section(food, {"collapsed": True}),
        vol.Required("home"): section(home, {"collapsed": True}),
        vol.Required("care"): section(care, {"collapsed": True}),
        vol.Required("sharing"): section(sharing, {"collapsed": False}),
    })


def _flatten(user_input: dict) -> dict:
    profile: dict = {}
    for value in user_input.values():
        if isinstance(value, dict):
            profile.update({k: v for k, v in value.items() if v not in (None, "", [])})
    return profile


class PersonProfilesConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """One entry holds everyone's profile."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self.async_show_form(step_id="user")
        # Start from what older setups put on each person (customize), so
        # nothing typed there before is lost.
        people = {}
        registry = er.async_get(self.hass)
        for state in self.hass.states.async_all("person"):
            imported = import_from_attributes(dict(state.attributes))
            entity = registry.async_get(state.entity_id)
            if imported and entity is not None:
                people[entity.unique_id] = {**imported, "shared_sections": list(DEFAULT_SHARED)}
        return self.async_create_entry(title="Person Profiles", data={}, options={CONF_PEOPLE: people})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PersonProfilesOptionsFlow()


class PersonProfilesOptionsFlow(config_entries.OptionsFlow):
    """Pick a person, then edit their profile."""

    _person: str | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._person = user_input["person"]
            return await self.async_step_profile()
        return self.async_show_form(step_id="init", data_schema=vol.Schema({
            vol.Required("person"): selector.EntitySelector(selector.EntitySelectorConfig(domain="person")),
        }))

    async def async_step_profile(self, user_input: dict[str, Any] | None = None):
        people = dict(self.config_entry.options.get(CONF_PEOPLE, {}))
        # Stored by the person's stable ID, so renaming them keeps the profile.
        entity = er.async_get(self.hass).async_get(self._person)
        person_id = entity.unique_id if entity is not None else self._person
        current = people.get(person_id, {"shared_sections": list(DEFAULT_SHARED)})
        if user_input is not None:
            people[person_id] = _flatten(user_input)
            people[person_id]["lives_here"] = bool(user_input.get("identity", {}).get("lives_here"))
            return self.async_create_entry(title="", data={**self.config_entry.options, CONF_PEOPLE: people})
        name = self.hass.states.get(self._person)
        tracked = bool(name and name.attributes.get("device_trackers"))
        return self.async_show_form(
            step_id="profile", data_schema=_profile_schema(current, tracked),
            description_placeholders={"person": name.name if name else self._person},
        )
