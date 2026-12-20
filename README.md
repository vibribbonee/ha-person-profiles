<img src="custom_components/person_profiles/brand/icon.png" alt="" width="64" height="64" align="right">

# Person Profiles

Pronouns, birthdays, contacts, food preferences and more for each person in Home Assistant, filled in with a form instead of YAML. Automations, voice assistants and other integrations read them from the person entity.

[![Add to Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=vibribbonee&repository=ha-person-profiles&category=integration)

<img src="docs/profile-form.jpg" alt="Editing a profile" width="420">

## What a profile holds

| Section | Fields | On the person entity |
| --- | --- | --- |
| Identity | lives here, preferred name, nicknames, pronouns, gender, birthday, languages | Shared by default |
| Contact | Telegram, Discord, Signal, Matrix, email, notify entity, preferred way to reach them | Shared by default |
| Food | diet, allergies, intolerances, dislikes, favorite foods | Your choice |
| At home | preferred temperature, wake-up time, bedtime, music | Your choice |
| Care | emergency contact, medical notes, accessibility needs, notes | Never |

Shared sections become attributes of `person.<name>`, such as `pronoun_possessive: their` or `age: 32`. Anyone who can use Home Assistant can see those, and history keeps them, so choose per person. Everything, shared or not, comes back from the `person_profiles.get` action, which only admins and integrations can call.

You also get:

- **Next birthday** sensors (with the age they turn) and a **Birthdays** calendar.
- **Residents** (`sensor.residents`): `home` while anyone who lives here is home. Everyone with a tracked phone counts, unless **Lives here** is off. Guests and wall tablets never count.

Profiles follow the person, so renaming them keeps everything.

## Setup

1. Install with the button above and restart Home Assistant.
2. **Settings → Devices & services → Add integration → Person Profiles.** Birthdays, pronouns and names already set with `homeassistant: customize` are imported.
3. **Configure** → pick a person → fill in what you like.

## For other integrations

```python
state = hass.states.get("person.alex")
state.attributes.get("birthday")          # "1990-03-14"
state.attributes.get("pronoun_subject")   # "they"
```

A missing attribute means unknown or not shared. `person_profiles.get` returns the whole profile.

## License

[MIT](LICENSE)
