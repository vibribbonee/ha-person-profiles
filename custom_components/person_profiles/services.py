"""person_profiles.get: a person's whole profile, for automations and integrations."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .profile import full_profile

GET_SCHEMA = vol.Schema({vol.Optional("person"): cv.entity_id})


def _profiles(hass: HomeAssistant) -> dict[str, dict]:
    """Profiles by current entity ID."""
    # Not async_loaded_entries: it is newer than the oldest Home Assistant this supports.
    entries = [entry for entry in hass.config_entries.async_entries(DOMAIN)
               if entry.state is ConfigEntryState.LOADED]
    return entries[0].runtime_data.people if entries else {}


async def _async_get(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    # Private sections (care notes, contact details not shared) are for admins
    # and integrations. An integration's call has no user.
    if call.context.user_id:
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None or not user.is_admin:
            raise Unauthorized(context=call.context)
    profiles = _profiles(hass)
    today = dt_util.now().date()
    person = call.data.get("person")
    if person:
        if person not in profiles:
            raise ServiceValidationError(f"{person} has no profile yet")
        return {"person": person, **full_profile(profiles[person], today)}
    return {"people": {entity_id: full_profile(profile, today) for entity_id, profile in profiles.items()}}


def async_register_services(hass: HomeAssistant) -> None:
    async def get(call: ServiceCall) -> ServiceResponse:
        return await _async_get(hass, call)

    hass.services.async_register(DOMAIN, "get", get, GET_SCHEMA, SupportsResponse.ONLY)
