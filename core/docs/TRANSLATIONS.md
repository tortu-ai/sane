# Translations

Sane's words live in string files, one per language, with English as the
base. Spanish (`es`) and French (`fr`) ship too. An admin can change any
string's wording in the database, without a release.

The order of a lookup, first hit wins:

1. an admin's override in the asked language;
2. the asked language's string file;
3. an English override;
4. the English string file;
5. the default the code gives, then the key itself.

## Keys

A key is dotted and starts with its owner: `sane.error.not_found`,
`sane.login.title`, `bugout.map.legend`. The same key is used in the
backend's files, the screens' files and the overrides table. The English
sentence is never the key, so rewording never breaks a lookup.

Role and permission names are strings like any other. Their keys come from
the access registry: `<owner>.role.<role>` and `<owner>.permission.<key>`
(`sane.permission.members.invite`), or the `label_key` an app passes.

## Backend (Babel)

Files: `sane_core/i18n/locales/<language>/LC_MESSAGES/sane.po`. The `msgid`
is the key, the `msgstr` the text. They are read at startup with Babel; no
`.mo` files are built.

Placeholders are plain `{name}` fields, filled with
`translate(key, params={"name": value})`. Values are turned into strings
first, and a text with anything fancier than `{name}` is shown unfilled.

```python
from sane_core.i18n import translate

translate("sane.error.group_slug_taken", params={"slug": "home"})
```

`translate` uses the request's language unless one is passed. The request's
language is the signed-in user's `preferred_language`, then the
`Accept-Language` header, then English (`sane_core.i18n.locale`).

### An app's own strings

An app keeps its own `.po` files under its id and loads them once at startup:

```python
from pathlib import Path
from sane_core.i18n import add_catalog

add_catalog(Path(__file__).parent / "locales", domain="bugout")
```

Its keys start with the app's id (`bugout.`) and may not be defined by
another catalog. The English file is required; other languages are optional
and fall back to English.

## Error messages

The error envelope keeps its stable machine `error` slug and now carries a
translated `message` (and `hint`). Responses say which language they used
in `Content-Language`.

Raise with a key:

```python
raise NotFoundError(key="bugout.error.landmark_not_found")
raise ValidationError(key="bugout.error.too_far", params={"km": 40})
```

Every slug has a generic text (`sane.error.<slug>`). An error raised with a
plain English message and no key shows that message in English, and the
generic slug text in other languages.

## Overrides

Table `translation_overrides` (see DATA_MODEL.md). API under
`/api/v1/i18n`, Sane admins only, each change audited
(`translation_override.set` / `.delete`):

| Method | Path | Does |
| --- | --- | --- |
| `GET` | `/overrides?language=&prefix=` | list overrides, with the file's text beside each |
| `PUT` | `/overrides/{language}/{key}` | body `{"text": "..."}`: add or replace |
| `DELETE` | `/overrides/{language}/{key}` | remove; the file's text shows again |

For a key the backend's files know, an override may use only the
placeholders the English text uses. A change applies at once in the worker
that saved it and in other workers within `I18N_OVERRIDES_REFRESH_SECONDS`
(default 60).

`GET /api/v1/i18n/messages?locale=es` is public: the role and permission
names and every override for one language, for the screens.

## Screens (next-intl)

- Files: `frontend/messages/<language>.json`, all under `sane`. ICU syntax
  (`{count, plural, one {# row} other {# rows}}`, `{rows, number}`).
- `frontend/i18n/request.ts` picks the locale: the `sane_locale` cookie (the
  user's choice, written from `/me` after sign-in and on the account page),
  then `Accept-Language`, then English. It lays the language's file over
  English and the backend's `/i18n/messages` over both, so overrides and role
  names reach the screens within about a minute. The server reaches the
  backend at `SANE_SERVER_API_URL`.
- `<html lang>` is the locale in use. Dates and numbers are formatted for the
  locale with next-intl's formatter, dates in the viewer's time zone.
- The API client sends the cookie's locale as `Accept-Language`, so error
  messages match the screens.

Users pick their language on the account page (`PATCH /api/v1/auth/me`
with `preferred_language`; `null` follows the browser).

## Machine translation

The Spanish and French files are machine translations waiting for a person
to check them. They say so:

- `.po`: a `# MACHINE-TRANSLATED` header comment line, and
  `Last-Translator: Machine translation (not yet reviewed)`;
- `.json`: `"_meta": {"machine_translated": "true"}`, and the language is
  listed in `MACHINE_TRANSLATED_LANGUAGES` in `frontend/i18n/config.ts`.

The account page tells the user when their language is machine-translated.
After a review, remove the marks (a test keeps the JSON mark and the list in
step).

## Adding a language

Add it to `SUPPORTED_LANGUAGES` (`sane_core/i18n/languages.py`) and
`LANGUAGES` (`frontend/i18n/config.ts`), add `sane.po` and the JSON file with
every key (tests check the keys and placeholders match English), and import
the JSON in `frontend/i18n/request.ts`.
