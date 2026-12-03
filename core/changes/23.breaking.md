**Sane runs only on Postgres, in development and tests too.** Sane refuses to
start when `DATABASE_URL` is a SQLite URL (or anything but
`postgresql+asyncpg://...`), in every `ENV`. The default `DATABASE_URL` is
now `postgresql+asyncpg://localhost:5432/sane`, and the `aiosqlite` driver is
no longer installed. Apps on Sane need a Postgres database wherever they run:
the dev `docker-compose.yml` now starts a `postgres:16` container (set
`POSTGRES_PASSWORD` in `.env`), and an app's test suite needs a Postgres
server too. SQLite dev data (the old `sane_dev_db` volume) is not carried over.
