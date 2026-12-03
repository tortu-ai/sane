**The backend tests run on Postgres.** The suite builds the schema once into a
template database and gives each test its own database cloned from it, so no
state is shared between tests. It reads the server from `TEST_DATABASE_URL`
(default `postgres:postgres@localhost:5432/sane_test`); CI runs it against a
`postgres:16` service container. The migration tests run on Postgres too.
