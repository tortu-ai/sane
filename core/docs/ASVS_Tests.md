# ASVS Tests

Sane's tests for OWASP ASVS 5.0 Level 1 carry a pytest marker naming the
requirements they check, for example `@pytest.mark.asvs("V7.4.1")`. The
checklist, with the tests for each requirement and the checks a person makes,
is [`ASVS_L1.md`](./ASVS_L1.md).

## Run them in Sane

From `core/backend`:

```sh
uv run pytest -m asvs
```

The marker and its fixtures come from the plugin `sane_core.testing.asvs`,
which `tests/conftest.py` loads for every run
(`pytest_plugins = ["sane_core.testing.asvs"]`).

## Run them in an app

Some checks work over HTTP against any app built on Sane. They live in
`sane_core/testing/asvs/checks.py` and test the routes Sane gives every app:
sign-up, sign-in, sessions, logout, account deletion, the admin routes, CSRF,
CORS and response headers. They say nothing about the app's own routes.

1. Load the plugin, in the app's top `tests/conftest.py`:

   ```python
   pytest_plugins = ["sane_core.testing.asvs"]
   ```

   or with `-p sane_core.testing.asvs` (on the command line, or in
   `addopts` in the app's `pyproject.toml`).

2. Collect the checks in one test module, for example `tests/test_asvs.py`:

   ```python
   from sane_core.testing.asvs.checks import *  # noqa: F403
   ```

3. Give the checks the app. In `tests/conftest.py`, override `asvs_app`
   with the app on a migrated test database:

   ```python
   import pytest

   @pytest.fixture
   def asvs_app(app):  # your own fixture that builds the app on a test database
       return app
   ```

   Without the override, `asvs_app` is `create_sane_app()` on the database
   `DATABASE_URL` names, which must be migrated (`python -m sane_core.cli db upgrade`).

4. Run them: `uv run pytest -m asvs`.

What the checks need:

- **pytest and pytest-asyncio**, as test dependencies. The plugin imports
  them, so never import `sane_core.testing` from app code.
- **Password sign-up on and open.** Checks that sign someone up skip, with
  the reason, when `AUTH_PASSWORD_ENABLED=false` or sign-ups are closed.
  Override `asvs_sign_up` to make accounts another way.
- **Rate limits on.** The sign-in limit check fails when
  `RATE_LIMIT_ENABLED=false`, since nothing would then stop password
  guessing. The client clears the rate-limit counters before and after
  each check.

The other fixtures are `asvs_client` (an httpx client on `asvs_app` that
keeps no cookies), `asvs_allowed_origin` (the first of `ALLOWED_ORIGINS`) and
`asvs_session_cookie` (`sane_session`).

## What stays in Sane's own suite

Tests that need Sane's internals stay in `core/backend/tests`, tagged the same
way: the source scans and the production-settings and migration checks in
`tests/test_asvs_core.py`, and the tagged tests that build users, groups and
sessions with Sane's own fixtures (for example `tests/auth/test_two_step_admins.py`).
An app can't supply those fixtures, and its own code needs its own tests.
