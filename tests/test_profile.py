"""Profile logic, without Home Assistant."""
from __future__ import annotations

from datetime import date

from custom_components.person_profiles.profile import (
    age_on, full_profile, import_from_attributes, next_birthday, parse_birthday, shared_attributes,
)

TODAY = date(2026, 11, 29)


def test_birthdays_in_both_old_and_iso_forms() -> None:
    assert parse_birthday("14-03-1990") == date(1990, 3, 14)
    assert parse_birthday("1990-03-14") == date(1990, 3, 14)
    assert parse_birthday("31-02-1990") is None
    assert parse_birthday("soon") is None


def test_next_birthday_and_leap_days() -> None:
    assert next_birthday(date(1990, 3, 14), TODAY) == date(2027, 3, 14)
    assert next_birthday(date(1990, 11, 29), TODAY) == TODAY
    assert next_birthday(date(2000, 2, 29), date(2027, 1, 1)) == date(2027, 2, 28)
    assert age_on(date(1990, 3, 14), date(2027, 3, 14)) == 37


def test_identity_is_shared_with_all_pronoun_forms() -> None:
    attributes = shared_attributes({"pronouns": "they_them", "birthday": "1990-03-14",
                                    "nicknames": "Alex, Lex", "allergies": "peanuts"}, TODAY)
    assert attributes["pronouns"] == "they/them"
    assert attributes["pronoun_possessive"] == "their"
    assert attributes["pronoun_reflexive"] == "themselves"
    assert attributes["birthday"] == "1990-03-14" and attributes["age"] == 36
    assert attributes["nicknames"] == ["Alex", "Lex"]
    assert "allergies" not in attributes, "food is not shared by default"


def test_custom_pronouns_and_care_is_never_shared() -> None:
    profile = {"pronouns": "custom", "pronoun_subject": "fae", "pronoun_object": "faer",
               "medical_notes": "asthma", "shared_sections": ["identity", "care"]}
    attributes = shared_attributes(profile, TODAY)
    assert attributes["pronouns"] == "fae/faer"
    assert "medical_notes" not in attributes
    assert full_profile(profile, TODAY)["medical_notes"] == "asthma"


def test_import_from_the_old_customize_block() -> None:
    profile = import_from_attributes({
        "birthday": "14-03-1990", "pronouns": "they/them", "pronoun1": "they", "gender": "non-binary",
        "telegram_username": "@alex_example", "discord_username": "someone", "friendly_name": "Alex",
    })
    assert profile == {"birthday": "1990-03-14", "pronouns": "they_them", "gender": "non-binary",
                       "telegram_username": "@alex_example", "discord_username": "someone"}
