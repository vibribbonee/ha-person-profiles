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
    assert attributes["birthday"] == "1990-03-14", "published as an ISO date"
    assert attributes["age"] == 36
    assert attributes["pronouns"] == "they/them" and attributes["pronoun_object"] == "them"
    assert attributes["telegram_username"] == "@alex_example"
    assert entry.options["people"]["alex"]["birthday"] == "1990-03-14", "stored by stable person ID"
    assert "sam" not in entry.options["people"], "nothing to import for Sam"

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



async def test_custom_pronouns_have_their_own_section(hass, people):
    entry = await _set_up(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"person": "person.sam"})
    sections = {key.schema: value for key, value in result["data_schema"].schema.items()}
    assert "pronoun_subject" not in [k.schema for k in sections["identity"].schema.schema]
    assert sections["custom_pronouns"].options["collapsed"] is True, "folded away for ready-made sets"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "identity": {"pronouns": "custom"},
        "custom_pronouns": {"pronoun_subject": "ze", "pronoun_object": "zir"},
        "contact": {}, "food": {}, "home": {}, "care": {},
        "sharing": {"shared_sections": ["identity"]},
    })
    await hass.async_block_till_done()
    sam = hass.states.get("person.sam").attributes
    assert sam["pronoun_subject"] == "ze" and sam["pronoun_object"] == "zir"

async def test_removing_the_integration_takes_its_attributes_away(hass, people):
    entry = await _set_up(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    attributes = hass.states.get(ALEX).attributes
    assert "age" not in attributes and "pronoun_object" not in attributes
    assert attributes["birthday"] == "14-03-1990", "the YAML customize value is back"


async def test_profiles_survive_reloading_the_core_config(hass, people, freezer):
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from unittest.mock import patch

    assert await async_setup_component(hass, "homeassistant", {})
    await _set_up(hass)
    # The real reload, with a configuration.yaml that has no customize left.
    with patch("homeassistant.config.async_hass_config_yaml", return_value={"homeassistant": {}}):
        await hass.services.async_call("homeassistant", "reload_core_config", blocking=True)
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await hass.services.async_call("homeassistant", "update_entity", {"entity_id": ALEX}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(ALEX).attributes.get("birthday") == "1990-03-14"


async def test_renaming_a_person_keeps_their_profile(hass, people):
    from homeassistant.helpers import entity_registry as er

    await _set_up(hass)
    er.async_get(hass).async_update_entity(ALEX, new_entity_id="person.lex")
    await hass.async_block_till_done()
    assert hass.states.get("person.lex").attributes["birthday"] == "1990-03-14"
    full = await hass.services.async_call(DOMAIN, "get", {"person": "person.lex"}, blocking=True,
                                          return_response=True)
    assert full["pronouns"] == "they/them"
    assert hass.states.get("sensor.alex_next_birthday").state == "2027-03-14", "the sensor follows along"


async def test_profiles_from_0_1_move_to_stable_ids(hass, people):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    old = MockConfigEntry(domain=DOMAIN, options={"people": {ALEX: {"birthday": "1990-03-14"}}})
    old.add_to_hass(hass)
    assert await hass.config_entries.async_setup(old.entry_id)
    await hass.async_block_till_done()
    assert old.options["people"] == {"alex": {"birthday": "1990-03-14"}}
    assert hass.states.get(ALEX).attributes["birthday"] == "1990-03-14"


async def test_residents_fill_themselves_and_profiles_can_opt_out(hass, freezer):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    hass.states.async_set("device_tracker.alex_phone", "not_home")
    hass.states.async_set("device_tracker.sam_phone", "not_home")
    assert await async_setup_component(hass, "person", {"person": [
        {"id": "alex", "name": "Alex", "device_trackers": ["device_tracker.alex_phone"]},
        {"id": "sam", "name": "Sam", "device_trackers": ["device_tracker.sam_phone"]},
        {"id": "tablet", "name": "Tablet"},
    ]})
    # Sam has a phone but is moving in later.
    entry = MockConfigEntry(domain=DOMAIN, options={"people": {"sam": {"lives_here": False}}})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    residents = hass.states.get("sensor.residents")
    assert residents.state == "not_home"
    assert residents.attributes["residents"] == ["person.alex"], "no tablet, and not Sam yet"
    assert hass.states.get("person.sam").attributes["lives_here"] is False

    hass.states.async_set("device_tracker.alex_phone", "home")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.residents").state == "home"
    hass.states.async_set("device_tracker.sam_phone", "home")
    hass.states.async_set("device_tracker.alex_phone", "not_home")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.residents").state == "not_home", "a visitor at home does not count"
    assert await hass.config_entries.async_unload(entry.entry_id)
