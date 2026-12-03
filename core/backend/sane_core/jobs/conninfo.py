# SPDX-License-Identifier: Apache-2.0
"""Turn Sane's ``DATABASE_URL`` into the libpq conninfo psycopg 3 needs.

Sane's URL is an SQLAlchemy one for asyncpg
(``postgresql+asyncpg://user:password@host:5432/name?ssl=require``);
procrastinate talks to Postgres through psycopg 3, which takes a libpq
connection string. Both reach the same database.
"""

from __future__ import annotations

from collections.abc import Mapping

from psycopg.conninfo import make_conninfo
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

#: The Postgres schema that holds procrastinate's tables (Alembic migration
#: d24ca4ea7cc2 creates it). Job connections search it first.
JOBS_SCHEMA = "procrastinate"

# URL query parameters libpq understands, passed through as they are.
_LIBPQ_PARAMS = frozenset(
    {
        "host",
        "port",
        "sslmode",
        "sslrootcert",
        "sslcert",
        "sslkey",
        "sslpassword",
        "application_name",
        "connect_timeout",
        "target_session_attrs",
        "options",
    }
)
# asyncpg's ``ssl`` values that are also libpq ``sslmode`` values.
_SSL_MODES = frozenset({"disable", "allow", "prefer", "require", "verify-ca", "verify-full"})
_SSL_ALIASES = {"true": "require", "false": "disable"}
# Settings for SQLAlchemy's asyncpg driver only; libpq has no use for them.
_ASYNCPG_ONLY = frozenset({"prepared_statement_cache_size", "prepared_statement_name_func"})


class JobsConfigError(ValueError):
    """DATABASE_URL can't be turned into a connection for the job queue."""


def _query_params(query: Mapping[str, str | tuple[str, ...]]) -> dict[str, str]:
    """Translate the URL's query parameters to libpq ones (see the caller)."""
    params: dict[str, str] = {}
    for key, value in query.items():
        if not isinstance(value, str):
            msg = f"DATABASE_URL gives the parameter {key!r} more than once."
            raise JobsConfigError(msg)
        if key in _ASYNCPG_ONLY:
            continue
        if key == "ssl":
            mode = _SSL_ALIASES.get(value.lower(), value.lower())
            if mode not in _SSL_MODES:
                msg = f"DATABASE_URL has ssl={value!r}, which is not a libpq sslmode."
                raise JobsConfigError(msg)
            params["sslmode"] = mode
        elif key in _LIBPQ_PARAMS:
            params[key] = value
        else:
            msg = (
                f"DATABASE_URL has the parameter {key!r}, which the job queue's "
                "driver (psycopg) does not understand."
            )
            raise JobsConfigError(msg)
    return params


def conninfo_from_database_url(database_url: str, *, schema: str | None = JOBS_SCHEMA) -> str:
    """Return the libpq conninfo for ``database_url``, searching ``schema`` first.

    ``ssl=...`` (asyncpg's name) becomes ``sslmode=...``; other libpq
    parameters pass through; asyncpg-only ones are dropped. Anything else is
    refused, so a setting is never silently lost. The message never includes
    the URL, which may hold a password.
    """
    try:
        url = make_url(database_url)
    except ArgumentError as exc:
        msg = "DATABASE_URL is not a valid database URL."
        raise JobsConfigError(msg) from exc
    if url.get_backend_name() != "postgresql":
        msg = "Background jobs need a Postgres DATABASE_URL (postgresql+asyncpg://...)."
        raise JobsConfigError(msg)

    params: dict[str, str | int] = {}
    if url.host:
        params["host"] = url.host
    if url.port:
        params["port"] = url.port
    if url.database:
        params["dbname"] = url.database
    if url.username:
        params["user"] = url.username
    if url.password is not None:
        params["password"] = str(url.password)

    params.update(_query_params(url.query))

    if schema:
        search_path = f"-c search_path={schema}"
        existing = params.get("options")
        params["options"] = f"{existing} {search_path}" if existing else search_path
    return make_conninfo(**params)
