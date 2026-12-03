"""Logs, request ids and error tracking (sane_core.observability)."""

from __future__ import annotations

import json
import logging
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from sane_core.config import get_settings
from sane_core.main import create_sane_app
from sane_core.observability import (
    ACCESS_EVENT,
    configure_logging,
    get_logger,
    init_error_tracking,
)
from sane_core.observability import errors as tracking
from sane_core.observability.access import UNMATCHED_ROUTE, route_template
from sane_core.observability.logs import REDACTED


def _access_lines(caplog: pytest.LogCaptureFixture) -> list[dict]:
    return [
        rec.msg for rec in caplog.records if rec.name == "sane.access" and isinstance(rec.msg, dict)
    ]


# ---------------------------------------------------------------------------
# Request ids
# ---------------------------------------------------------------------------


async def test_every_response_has_a_request_id(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert len(resp.headers["x-request-id"]) == 32


async def test_a_valid_incoming_request_id_is_kept(client: AsyncClient) -> None:
    rid = str(uuid.uuid4())
    resp = await client.get("/api/v1/health", headers={"X-Request-ID": rid})
    assert resp.headers["x-request-id"] == rid


async def test_an_invalid_incoming_request_id_is_replaced(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health", headers={"X-Request-ID": "x; drop table"})
    assert resp.headers["x-request-id"] != "x; drop table"


async def test_error_envelope_trace_id_is_the_request_id(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@example.com", "password": "pw-123456789"},
        headers={"Origin": "https://evil.example"},
    )
    assert resp.status_code == 403
    assert resp.json()["trace_id"] == resp.headers["x-request-id"]


async def test_cors_exposes_the_request_id(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert "x-request-id" in resp.headers["access-control-expose-headers"].lower()


# ---------------------------------------------------------------------------
# Access log
# ---------------------------------------------------------------------------


async def test_one_access_line_per_request(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="sane.access"):
        resp = await client.get("/api/v1/health?token=secret-value")
    lines = _access_lines(caplog)
    assert len(lines) == 1
    line = lines[0]
    assert line["event"] == ACCESS_EVENT
    assert line["method"] == "GET"
    assert line["route"] == "/api/v1/health"
    assert line["status"] == 200
    assert line["duration_ms"] >= 0
    assert line["request_id"] == resp.headers["x-request-id"]
    assert "secret-value" not in json.dumps(line)


async def test_access_line_logs_the_template_not_the_id(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    theme_id = str(uuid.uuid4())
    with caplog.at_level(logging.INFO, logger="sane.access"):
        resp = await client.get(f"/api/v1/themes/{theme_id}")
    assert resp.status_code == 401
    (line,) = _access_lines(caplog)
    assert line["route"] == "/api/v1/themes/{theme_id}"
    assert theme_id not in json.dumps(line)


async def test_unmatched_and_failed_requests_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    app = create_sane_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("kaboom")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    with caplog.at_level(logging.INFO, logger="sane.access"):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/nope")).status_code == 404
            assert (await client.get("/boom")).status_code == 500
    lines = _access_lines(caplog)
    assert [(ln["route"], ln["status"]) for ln in lines] == [
        (UNMATCHED_ROUTE, 404),
        ("/boom", 500),
    ]


class _Route:
    def __init__(self, path_format: str) -> None:
        self.path_format = path_format


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ({"path": "/x"}, UNMATCHED_ROUTE),
        # Route nested under an included router's prefix.
        (
            {
                "route": _Route("/{post_id}"),
                "path": "/api/v1/posts/42",
                "path_params": {"post_id": 42},
            },
            "/api/v1/posts/{post_id}",
        ),
        # A parameter in the prefix is templated too.
        (
            {
                "route": _Route("/members"),
                "path": "/api/v1/groups/g-1/members",
                "path_params": {"group_id": "g-1"},
            },
            "/api/v1/groups/{group_id}/members",
        ),
        # A route whose own path is empty (the prefix is the whole path).
        ({"route": _Route(""), "path": "/api/v1/groups", "path_params": {}}, "/api/v1/groups"),
        # Path doesn't end with the rendered route: fall back to the template.
        ({"route": _Route("/a/{x}"), "path": "/b/1", "path_params": {"x": "2"}}, "/a/{x}"),
    ],
)
def test_route_template(scope: dict, expected: str) -> None:
    assert route_template(scope) == expected


async def test_websocket_scopes_are_not_access_logged() -> None:
    from sane_core.observability import AccessLogMiddleware  # noqa: PLC0415

    seen: list[str] = []

    async def inner(scope, receive, send) -> None:
        seen.append(scope["type"])

    await AccessLogMiddleware(inner)({"type": "websocket"}, None, None)
    assert seen == ["websocket"]


# ---------------------------------------------------------------------------
# Log configuration
# ---------------------------------------------------------------------------


@pytest.fixture
def json_logs(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture):
    """JSON logs, with the handler made after capsys took over stderr."""
    monkeypatch.setenv("LOG_FORMAT", "json")
    get_settings.cache_clear()
    configure_logging(get_settings())
    yield
    monkeypatch.delenv("LOG_FORMAT")
    get_settings.cache_clear()
    configure_logging(get_settings())


def _json_lines(err: str) -> list[dict]:
    return [json.loads(line) for line in err.splitlines() if line.startswith("{")]


def test_json_lines_redact_secrets(json_logs, capsys: pytest.CaptureFixture) -> None:
    log = get_logger("tests.observability")
    log.info(
        "thing.done",
        password="hunter2",
        session_token="abc",
        Authorization="Bearer x",
        email="a@example.com",
        user_id="u1",
    )
    log.debug("debug.only", email="b@example.com")
    logging.getLogger("tests.stdlib").warning("legacy %s", "line")
    lines = _json_lines(capsys.readouterr().err)
    done = next(ln for ln in lines if ln["event"] == "thing.done")
    assert done["password"] == done["session_token"] == done["Authorization"] == REDACTED
    assert done["email"] == REDACTED
    assert done["user_id"] == "u1"
    assert done["level"] == "info"
    assert done["logger"] == "tests.observability"
    assert done["timestamp"].endswith("Z")
    legacy = next(ln for ln in lines if ln["event"] == "legacy line")
    assert legacy["level"] == "warning"


def test_exceptions_render_in_json(json_logs, capsys: pytest.CaptureFixture) -> None:
    try:
        raise ValueError("bad")
    except ValueError:
        logging.getLogger("tests.stdlib").exception("it.failed")
    (line,) = [ln for ln in _json_lines(capsys.readouterr().err) if ln["event"] == "it.failed"]
    assert "ValueError: bad" in line["exception"]


def test_debug_keeps_email(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setenv("LOG_FORMAT", "json")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    get_settings.cache_clear()
    configure_logging(get_settings())
    try:
        get_logger("tests.observability").debug("debug.only", email="b@example.com")
        (line,) = [ln for ln in _json_lines(capsys.readouterr().err) if ln["event"] == "debug.only"]
        assert line["email"] == "b@example.com"
    finally:
        monkeypatch.delenv("LOG_FORMAT")
        monkeypatch.delenv("LOG_LEVEL")
        get_settings.cache_clear()
        configure_logging(get_settings())


def test_configure_is_idempotent_and_quiets_noisy_loggers() -> None:
    settings = get_settings()
    configure_logging(settings)
    configure_logging(settings)
    ours = [h for h in logging.getLogger().handlers if getattr(h, "_sane_log_handler", False)]
    assert len(ours) == 1
    assert logging.getLogger("uvicorn.access").disabled is True
    assert logging.getLogger("uvicorn.error").propagate is True
    assert logging.getLogger("httpx").level == logging.WARNING


@pytest.mark.parametrize(
    ("env", "fmt", "expected"),
    [
        ("test", "auto", False),
        ("test", "json", True),
        ("test", "console", False),
    ],
)
def test_log_json_switch(monkeypatch: pytest.MonkeyPatch, env, fmt, expected) -> None:
    monkeypatch.setenv("ENV", env)
    monkeypatch.setenv("LOG_FORMAT", fmt)
    get_settings.cache_clear()
    assert get_settings().log_json is expected


def test_production_defaults_to_json(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings().model_copy(update={"env": "production"})
    assert settings.log_json is True


# ---------------------------------------------------------------------------
# Error tracking
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_sentry(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []
    monkeypatch.setattr(tracking.sentry_sdk, "init", lambda **kw: calls.append(kw))
    monkeypatch.setattr(tracking, "_initialised_dsn", None)
    return calls


def test_no_dsn_no_sentry(fake_sentry: list[dict]) -> None:
    assert init_error_tracking(get_settings()) is False
    assert fake_sentry == []


def test_dsn_initialises_sentry_once_without_pii(
    monkeypatch: pytest.MonkeyPatch, fake_sentry: list[dict]
) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://key@glitchtip.example/1")
    get_settings.cache_clear()
    assert init_error_tracking(get_settings()) is True
    assert init_error_tracking(get_settings()) is True
    (kwargs,) = fake_sentry
    assert kwargs["dsn"] == "https://key@glitchtip.example/1"
    assert kwargs["send_default_pii"] is False
    assert kwargs["include_local_variables"] is False
    assert kwargs["max_request_body_size"] == "never"
    assert kwargs["environment"] == "test"
    assert kwargs["before_send"] is tracking.scrub_event


def test_scrub_event_drops_query_cookies_and_body() -> None:
    event = {
        "request": {
            "url": "https://sane.example/api/v1/auth/oauth/google/callback?code=abc",
            "query_string": "code=abc",
            "cookies": {"sane_session": "x"},
            "data": {"password": "y"},
            "method": "GET",
        }
    }
    scrubbed = tracking.scrub_event(event, {})
    assert scrubbed["request"] == {
        "url": "https://sane.example/api/v1/auth/oauth/google/callback",
        "method": "GET",
    }
    assert tracking.scrub_event({"message": "m"}, {}) == {"message": "m"}
