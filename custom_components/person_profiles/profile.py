"""What a profile holds, and what of it other integrations get to see.

Pure functions only, so they are tested without Home Assistant.
"""
from __future__ import annotations

import re
from datetime import date

# Sections of a profile. Fields of a "shared" section are put on the person
# entity as attributes; the rest only come back from the person_profiles.get
# action, which admins and integrations (no user) may call.
SECTIONS: dict[str, tuple[str, ...]] = {
    "identity": (
        "lives_here", "preferred_name", "nicknames", "pronouns", "pronoun_subject", "pronoun_object",
        "pronoun_possessive", "pronoun_possessive_pronoun", "pronoun_reflexive",
        "gender", "birthday", "languages",
    ),
    "contact": (
        "telegram_username", "telegram_chat_id", "discord_username", "signal", "matrix",
        "email", "notify_entity", "preferred_contact",
    ),
    "food": ("diet", "allergies", "intolerances", "dislikes", "favourite_foods"),
    "home": ("preferred_temperature", "wake_time", "bedtime", "favourite_artists", "music_genres"),
    "care": ("emergency_contact", "medical_notes", "accessibility", "notes"),
}
DEFAULT_SHARED = ("identity", "contact")
# Never put on the person entity, whatever is chosen.
NEVER_SHARED = ("care",)

LIST_FIELDS = {"nicknames", "languages", "allergies", "intolerances", "dislikes",
               "favourite_foods", "favourite_artists", "music_genres"}

PRONOUN_SETS: dict[str, tuple[str, str, str, str, str]] = {
    # subject, object, possessive adjective, possessive pronoun, reflexive
    "they_them": ("they", "them", "their", "theirs", "themselves"),
    "she_her": ("she", "her", "her", "hers", "herself"),
    "he_him": ("he", "him", "his", "his", "himself"),
    "it_its": ("it", "it", "its", "its", "itself"),
    "xe_xem": ("xe", "xem", "xyr", "xyrs", "xemself"),
}
PRONOUN_FORM_FIELDS = ("pronoun_subject", "pronoun_object", "pronoun_possessive",
                       "pronoun_possessive_pronoun", "pronoun_reflexive")

DIETS = ("vegetarian", "vegan", "pescatarian", "halal", "kosher", "gluten_free",
         "lactose_free", "low_sugar", "no_pork", "no_alcohol")


def split_list(value) -> list[str]:
    """'a, b; c' or ['a', 'b'] -> ['a', 'b', 'c'], without empties or repeats."""
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple)) else re.split(r"[,;\n]", str(value))
    return list(dict.fromkeys(str(item).strip() for item in items if str(item).strip()))


def _pronoun_key(value) -> str:
    return str(value or "").strip().lower().replace("/", "_")


def pronoun_label(profile: dict) -> str | None:
    """How the pronouns read: "they/them", "any pronouns", or the custom pair."""
    key = _pronoun_key(profile.get("pronouns"))
    if key in PRONOUN_SETS:
        return key.replace("_", "/")
    if key == "any":
        return "any pronouns"
    forms = pronoun_forms(profile)
    if forms.get("pronoun_subject") and forms.get("pronoun_object"):
        return f"{forms['pronoun_subject']}/{forms['pronoun_object']}"
    return None


def pronoun_forms(profile: dict) -> dict[str, str]:
    """The five forms for the chosen set; a custom set uses the typed forms."""
    forms = PRONOUN_SETS.get(_pronoun_key(profile.get("pronouns")))
    if forms:
        return dict(zip(PRONOUN_FORM_FIELDS, forms))
    return {field: str(profile[field]).strip() for field in PRONOUN_FORM_FIELDS if profile.get(field)}


def parse_birthday(value) -> date | None:
    """ISO dates, and the day-month-year form the old customize block used."""
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for pattern, order in ((r"(\d{4})-(\d{1,2})-(\d{1,2})", "ymd"), (r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", "dmy")):
        if match := re.fullmatch(pattern, text):
            numbers = [int(part) for part in match.groups()]
            year, month, day = numbers if order == "ymd" else (numbers[2], numbers[1], numbers[0])
            try:
                return date(year, month, day)
            except ValueError:
                return None
    return None


def next_birthday(born: date, today: date) -> date:
    """The next birthday on or after today; 29 February falls on 28 February."""
    def on(year: int) -> date:
        try:
            return born.replace(year=year)
        except ValueError:
            return date(year, 2, 28)
    upcoming = on(today.year)
    return upcoming if upcoming >= today else on(today.year + 1)


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def shared_attributes(profile: dict, today: date) -> dict:
    """The attributes put on the person entity for this profile."""
    shared = set(profile.get("shared_sections", DEFAULT_SHARED)) - set(NEVER_SHARED)
    values = {**profile, **pronoun_forms(profile), "pronouns": pronoun_label(profile)}
    attributes: dict = {}
    for section in SECTIONS:
        if section not in shared:
            continue
        for field in SECTIONS[section]:
            value = values.get(field)
            if field in LIST_FIELDS or field == "diet":
                value = split_list(value)
            if value in (None, "", []):
                continue
            attributes[field] = value
    if "identity" in shared and (born := parse_birthday(profile.get("birthday"))):
        attributes["birthday"] = born.isoformat()
        attributes["age"] = age_on(born, today)
    return attributes


def full_profile(profile: dict, today: date) -> dict:
    """Everything, normalised, for the get action."""
    everything = {**profile, "shared_sections": list(SECTIONS)}
    result = shared_attributes(everything, today)
    for field in SECTIONS["care"]:
        if profile.get(field):
            result[field] = profile[field]
    result["shared_sections"] = list(profile.get("shared_sections", DEFAULT_SHARED))
    return result


# Old `homeassistant: customize` keys -> profile fields.
_IMPORT_KEYS = {
    "birthday": "birthday", "birth_date": "birthday", "date_of_birth": "birthday",
    "gender": "gender", "telegram_username": "telegram_username",
    "discord_username": "discord_username", "preferred_name": "preferred_name",
}


def import_from_attributes(attributes: dict) -> dict:
    """Prefill a profile from attributes an older setup put on the person."""
    profile: dict = {}
    for key, field in _IMPORT_KEYS.items():
        if attributes.get(key) and field not in profile:
            profile[field] = str(attributes[key]).strip()
    if born := parse_birthday(profile.get("birthday")):
        profile["birthday"] = born.isoformat()
    else:
        profile.pop("birthday", None)
    pronouns = _pronoun_key(attributes.get("pronouns"))
    if pronouns in PRONOUN_SETS:
        profile["pronouns"] = pronouns
    elif pronouns or attributes.get("pronoun1"):
        profile["pronouns"] = "custom"
        old = (attributes.get("pronoun1"), attributes.get("pronoun2"), None, attributes.get("pronoun3"), None)
        for field, value in zip(PRONOUN_FORM_FIELDS, old):
            if value:
                profile[field] = str(value).strip()
    return profile
