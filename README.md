<img src="custom_components/person_profiles/brand/icon.png" alt="" width="64" height="64" align="right">

# Person Profiles

Pronouns, birthdays, contacts, food preferences and more for each person in Home Assistant, edited in a form instead of YAML. Other integrations, automations and voice assistants read them straight from the person entity.

[![Add to Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=vibribbonee&repository=ha-person-profiles&category=integration)

## What a profile holds

| Section | Fields | On the person entity |
| --- | --- | --- |
| Identity | lives here, preferred name, nicknames, pronouns (all five forms), gender, birthday, languages | Shared by default |
| Contact | Telegram username and chat ID, Discord, Signal, Matrix, email, notification entity, preferred way to reach them | Shared by default |
| Food | diet, allergies, intolerances, dislikes, favourite foods | Your choice |
| At home | preferred temperature, wake-up time, bedtime, favourite artists, music genres | Your choice |
| Care | emergency contact, medical notes, accessibility needs, other notes | Never |

Shared sections become attributes of `person.<name>`, for example `pronoun_possessive: their`, `birthday: 1990-03-14` and `age: 36`. Anyone with access to Home Assistant can read those, and they are kept in history, so choose per person what to share. Everything, shared or not, comes back from the `person_profiles.get` action, which only admins and integrations can call.

**Residents** (`sensor.residents`) is `home` while anyone who lives here is home and `not_home` otherwise, like a group of the household that fills itself: everyone with a tracked phone counts, unless their profile says **Lives here** is off (someone moving in later, or a regular visitor). Tablets and guest logins without a tracked phone never count. Its attributes list the residents and who of them is home.

Profiles are stored by each person's internal ID, so renaming a person (or their entity ID) keeps their profile, attributes and sensors.

Each person with a birthday also gets a **next birthday** sensor (with the age they turn and the days until), and everyone's birthdays appear in the **Birthdays** calendar.

## For other integrations

Read attributes from the person entity:

```python
state = hass.states.get("person.alex")
state.attributes.get("birthday")          # "1990-03-14" (ISO)
state.attributes.get("pronoun_subject")   # "they"
state.attributes.get("telegram_username")
```

Or call `person_profiles.get` (with `person`, or without for everyone) to get the whole profile, including fields that are not shared. Attributes are only present when filled in and shared; treat a missing attribute as unknown.

## Setup

1. Install with the button above (or add the custom repository in the Marketplace, category Integration) and restart Home Assistant.
2. Add **Person Profiles** under **Settings → Devices & services**. Details already set on people with `homeassistant: customize` (birthday, pronouns, gender, Telegram and Discord names) are imported.
3. Edit a profile with **Configure**: pick a person, fill in what you like, choose what to share.
4. Once the profiles look right, remove those `customize` lines from `configuration.yaml`. Profile values win over customize anyway.

## Contributing

Pull requests are welcome. Describe the change and how you tested it.

## License

[MIT](LICENSE)
