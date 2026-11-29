"""Profiles on real person entities, edited from Configure."""
from __future__ import annotations

import pytest
from homeassistant.core_config import DATA_CUSTOMIZE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers.entity_values import EntityValues
from homeassistant.setup import async_setup_component

from custom_components.person_profiles.const import DOMAIN

ALEX = "person.alex"


@pytest.fixture
async def people(hass, freezer):
    freezer.move_to("2026-11-29 12:00:00+01:00")
    # The old way: details typed into homeassistant: customize.
    hass.data[DATA_CUSTOMIZE] = EntityValues({ALEX: {
        "birthday": "14-03-1990", "pronouns": "they/them", "gender": "non-binary",
        "telegram_username": "@alex_example", "pronoun1": "they",
    }})
    assert await async_setup_component(hass, "person", {"person": [
        {"id": "alex", "name": "Alex"}, {"id": "sam", "name": "Sam"},
    ]})
    await hass.async_block_till_done()


async def _set_up(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0]


async def test_setup_imports_customize_and_publishes_iso_birthday(hass, people):
    entry = await _set_up(hass)
    attributes = hass.states.get(ALEX).attributes
    assert attributes["birthday"] == "1990-03-14", "ISO, so GLaDOS can read it"
    assert attributes["age"] == 36
    assert attributes["pronouns"] == "they/them" and attributes["pronoun_object"] == "them"
    assert attributes["telegram_username"] == "@alex_example"
    assert entry.options["people"][ALEX]["birthday"] == "1990-03-14"
    assert "person.sam" not in entry.options["people"], "nothing to import for Sam"

    sensor = hass.states.get("sensor.alex_next_birthday")
    assert sensor.state == "2027-03-14" and sensor.attributes["turns"] == 37
    events = await hass.services.async_call(
        "calendar", "get_events", {"entity_id": "calendar.birthdays", "duration": {"days": 120}},
        blocking=True, return_response=True)
    assert [e["summary"] for e in events["calendar.birthdays"]["events"]] == ["Alex's birthday (37)"]


async def test_edit_a_profile_and_keep_private_fields_off_the_person(hass, people, hass_admin_user, hass_read_only_user):
    entry = await _set_up(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"person": "person.sam"})
    assert result["step_id"] == "profile"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "identity": {"preferred_name": "Sam", "pronouns": "she_her", "birthday": "1992-08-21"},
        "contact": {"telegram_username": "@sam_example"},
        "food": {"diet": ["vegetarian"], "allergies": "peanuts, shellfish"},
        "home": {}, "care": {"emergency_contact": "Jordan 0600000000"},
        "sharing": {"shared_sections": ["identity", "food"]},
    })
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    sam = hass.states.get("person.sam").attributes
    assert sam["pronouns"] == "she/her" and sam["allergies"] == ["peanuts", "shellfish"]
    assert "telegram_username" not in sam, "contact is not shared for Sam"
    assert "emergency_contact" not in sam
    assert hass.states.get(ALEX).attributes["birthday"] == "1990-03-14", "Alex untouched"
    assert hass.states.get("sensor.sam_next_birthday").state == "2027-08-21"

    full = await hass.services.async_call(DOMAIN, "get", {"person": "person.sam"}, blocking=True,
                                          return_response=True)
    assert full["telegram_username"] == "@sam_example" and full["emergency_contact"] == "Jordan 0600000000"
    from homeassistant.core import Context
    with pytest.raises(Unauthorized):
        await hass.services.async_call(DOMAIN, "get", {}, blocking=True, return_response=True,
                                       context=Context(user_id=hass_read_only_user.id))
    everyone = await hass.services.async_call(DOMAIN, "get", {}, blocking=True, return_response=True,
                                              context=Context(user_id=hass_admin_user.id))
    assert set(everyone["people"]) == {ALEX, "person.sam"}


async def test_removing_the_integration_takes_its_attributes_away(hass, people):
    entry = await _set_up(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    attributes = hass.states.get(ALEX).attributes
    assert "age" not in attributes and "pronoun_object" not in attributes
    assert attributes["birthday"] == "14-03-1990", "the YAML customize value is back"
