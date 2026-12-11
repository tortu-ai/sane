"""Doctor registry + per-check OK/WARN/FAIL matrix (T023, data-model §3)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sane_cli import manifest as manifest_mod
from sane_cli.doctor.checks import devserver, persistence, plugins, secrets
from sane_cli.doctor.checks import manifest as manifest_checks
from sane_cli.doctor.registry import CheckContext, Status, run_all
from tests.conftest import manifest_fields


def make_ctx(
    tmp_path: Path,
    *,
    fields: str | None = None,
    table: bool = True,
    resolver=None,
    home: Path | None = None,
) -> CheckContext:
    root = tmp_path / "app"
    backend = root / "backend"
    backend.mkdir(parents=True, exist_ok=True)
    pyproject = backend / "pyproject.toml"
    if table:
        body = fields if fields is not None else manifest_fields()
        pyproject.write_text(f"[tool.sane]\n{body}\n", encoding="utf-8")
    else:
        pyproject.write_text("[project]\nname='x'\n".replace("'", '"'), encoding="utf-8")
    loaded, errors, unknown = manifest_mod.load(pyproject)
    raw = manifest_mod._read_sane_table(pyproject)
    return CheckContext(
        app_root=root,
        pyproject_path=pyproject,
        manifest=loaded,
        errors=errors,
        unknown_keys=unknown,
        table_found=raw is not None,
        raw_keys=[str(k) for k in raw] if raw is not None else [],
        resolver=resolver or (lambda host: ["127.0.0.1"]),
        home=home or (tmp_path / "sane-home"),
    )


# --- manifest-present ---------------------------------------------------------


def test_manifest_present_ok(tmp_path):
    ctx = make_ctx(tmp_path)
    assert manifest_checks.manifest_present(ctx).status == Status.OK


def test_manifest_present_fail_when_absent(tmp_path):
    ctx = make_ctx(tmp_path, table=False)
    result = manifest_checks.manifest_present(ctx)
    assert result.status == Status.FAIL
    assert result.remedy


# --- manifest-schema ----------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"sane_core_version": "not-semver"},
        {"app_prefix": "Bad Prefix"},
        {"production_hostname": "localhost"},
        {"sane_cli_version": "v1"},
        {"scaffolded_at": "yesterday"},
    ],
)
def test_manifest_schema_fail_per_field(tmp_path, overrides):
    ctx = make_ctx(tmp_path, fields=manifest_fields(overrides=overrides))
    result = manifest_checks.manifest_schema(ctx)
    assert result.status == Status.FAIL
    (field_name,) = overrides
    assert field_name in result.detail
    assert field_name in (result.remedy or "")


def test_manifest_schema_missing_field_fails(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(omit=("app_prefix",)))
    result = manifest_checks.manifest_schema(ctx)
    assert result.status == Status.FAIL
    assert "app_prefix" in result.detail


def test_manifest_schema_unknown_keys_warn(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(extra='future_key = "x"'))
    result = manifest_checks.manifest_schema(ctx)
    assert result.status == Status.WARN
    assert "future_key" in result.detail


def test_manifest_schema_ok(tmp_path):
    ctx = make_ctx(tmp_path)
    assert manifest_checks.manifest_schema(ctx).status == Status.OK


# --- manifest-contract ---------------------------------------------------------


def test_manifest_contract_field_removed_fails(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(omit=("production_hostname",)))
    result = manifest_checks.manifest_contract(ctx)
    assert result.status == Status.FAIL
    assert "production_hostname" in result.detail


def test_manifest_contract_newer_scaffolder_warns(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(sane_cli_version="99.0.0"))
    result = manifest_checks.manifest_contract(ctx)
    assert result.status == Status.WARN
    assert "99.0.0" in result.detail


def test_manifest_contract_ok(tmp_path):
    ctx = make_ctx(tmp_path)
    assert manifest_checks.manifest_contract(ctx).status == Status.OK


def test_manifest_contract_accepts_legacy_sane_base_version(tmp_path):
    """Apps scaffolded by sane-base carry sane_base_version; that's still intact."""
    fields = manifest_fields(omit=("sane_cli_version",), extra='sane_base_version = "99.0.0"')
    ctx = make_ctx(tmp_path, fields=fields)
    result = manifest_checks.manifest_contract(ctx)
    # Written by sane-base under its own numbering: never "newer than this CLI".
    assert result.status == Status.OK, result.detail


# --- plugin-compat --------------------------------------------------------------


def _install_plugin(root: Path, name: str, payload) -> None:
    plugin_dir = root / "plugins" / name
    plugin_dir.mkdir(parents=True)
    if payload is not None:
        (plugin_dir / "sane-plugin.json").write_text(payload, encoding="utf-8")


def test_plugin_compat_zero_plugins_ok(tmp_path):
    ctx = make_ctx(tmp_path)
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.OK
    assert "no plugins" in result.detail


def test_plugin_compat_range_includes_pin_ok(tmp_path):
    ctx = make_ctx(tmp_path)
    _install_plugin(
        ctx.app_root, "alpha", json.dumps({"sane_core_compatibility": ">=0.1.0,<0.2.0"})
    )
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.OK


def test_plugin_compat_range_excludes_pin_fails_naming_all_three(tmp_path):
    ctx = make_ctx(tmp_path)
    _install_plugin(ctx.app_root, "beta", json.dumps({"sane_core_compatibility": ">=0.2.0"}))
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.FAIL
    assert "beta" in result.detail
    assert ">=0.2.0" in result.detail
    assert "0.1.0" in result.detail


def test_plugin_compat_missing_manifest_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    _install_plugin(ctx.app_root, "gamma", None)
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.WARN
    assert "gamma" in result.detail


def test_plugin_compat_unreadable_manifest_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    _install_plugin(ctx.app_root, "delta", "{not json")
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.WARN


def test_plugin_compat_bad_range_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    _install_plugin(ctx.app_root, "eps", json.dumps({"sane_core_compatibility": "~weird"}))
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.WARN


def test_plugin_compat_invalid_pin_warns(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(pin="garbage"))
    _install_plugin(ctx.app_root, "zeta", json.dumps({"sane_core_compatibility": ">=0.1.0"}))
    result = plugins.plugin_compat(ctx)
    assert result.status == Status.WARN


def test_range_contains_operators():
    from sane_cli.semver import SemVer

    v = SemVer.parse("0.1.5")
    assert plugins.range_contains(">=0.1.0,<0.2.0", v)
    assert not plugins.range_contains(">=0.2.0", v)
    assert plugins.range_contains("==0.1.5", v)
    assert plugins.range_contains("!=0.1.4", v)
    assert not plugins.range_contains("!=0.1.5", v)
    assert plugins.range_contains(">0.1.4,<=0.1.5", v)
    with pytest.raises(ValueError):
        plugins.range_contains("~0.1", v)
    with pytest.raises(ValueError):
        plugins.range_contains(">=0.1.0,,", v)


# --- dev-server ------------------------------------------------------------------


def test_dev_server_loopback_and_cert_ok(tmp_path):
    home = tmp_path / "sane-home"
    (home / "certs").mkdir(parents=True)
    (home / "certs" / "_wildcard.localhost.pem").write_text("cert", encoding="utf-8")
    ctx = make_ctx(tmp_path, resolver=lambda host: ["127.0.0.1"], home=home)
    result = devserver.dev_server(ctx)
    assert result.status == Status.OK


def test_dev_server_local_cert_dir_counts(tmp_path):
    ctx = make_ctx(tmp_path, resolver=lambda host: ["127.0.0.1"])
    certs = ctx.app_root / ".dev-certs"
    certs.mkdir()
    (certs / "demo.localhost.pem").write_text("cert", encoding="utf-8")
    assert devserver.dev_server(ctx).status == Status.OK


def test_dev_server_no_cert_warns_http_fallback(tmp_path):
    ctx = make_ctx(tmp_path, resolver=lambda host: ["127.0.0.1", "::1"])
    result = devserver.dev_server(ctx)
    assert result.status == Status.WARN
    assert "HTTP fallback" in result.detail
    assert "mkcert" in (result.remedy or "")


def test_dev_server_resolution_failure_prints_hosts_remedy(tmp_path):
    ctx = make_ctx(tmp_path, resolver=lambda host: [])
    result = devserver.dev_server(ctx)
    assert result.status == Status.FAIL
    assert "127.0.0.1 demo.localhost" in (result.remedy or "")


def test_dev_server_off_loopback_fails(tmp_path):
    ctx = make_ctx(tmp_path, resolver=lambda host: ["10.0.0.5"])
    result = devserver.dev_server(ctx)
    assert result.status == Status.FAIL
    assert "10.0.0.5" in result.detail


def test_dev_server_invalid_manifest_warns(tmp_path):
    ctx = make_ctx(tmp_path, fields=manifest_fields(omit=("app_prefix",)))
    assert devserver.dev_server(ctx).status == Status.WARN


# --- persistence-durable ---------------------------------------------------------

_DURABLE_DESCRIPTOR = (
    '[tool.sane.persistence]\nmode = "durable-volume"\n'
    'mount = "/data"\nurl_env = "DEMO_DATABASE_URL"\n'
)
_EPHEMERAL_DESCRIPTOR = (
    '[tool.sane.persistence]\nmode = "ephemeral"\nmount = "/data"\nurl_env = "DEMO_DATABASE_URL"\n'
)
_MANAGED_DB_DESCRIPTOR = (
    '[tool.sane.persistence]\nmode = "managed-db"\nmount = "/data"\nurl_env = "DEMO_DATABASE_URL"\n'
)

_CONFORMANT_COMPOSE = """\
services:
  backend:
    environment:
      - DEMO_DATABASE_URL=sqlite+aiosqlite:////data/demo.db
    volumes:
      - demo_db:/data
volumes:
  demo_db:
    name: demo_db
"""

_EPHEMERAL_COMPOSE = """\
services:
  backend:
    environment:
      - DEMO_DATABASE_URL=sqlite+aiosqlite:///./demo.db
"""

_MANAGED_DB_COMPOSE = """\
services:
  backend:
    environment:
      - DEMO_DATABASE_URL=postgresql+asyncpg://user:pw@db:5432/demo
"""


def _with_persistence(tmp_path, descriptor: str, compose: str | None):
    ctx = make_ctx(tmp_path, fields=f"{manifest_fields()}\n{descriptor}")
    if compose is not None:
        deploy = ctx.app_root / "deploy"
        deploy.mkdir(parents=True, exist_ok=True)
        (deploy / "docker-compose.dev.yml").write_text(compose, encoding="utf-8")
    return ctx


def test_persistence_durable_ok_conformant(tmp_path):
    ctx = _with_persistence(tmp_path, _DURABLE_DESCRIPTOR, _CONFORMANT_COMPOSE)
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.OK
    assert "durable" in result.detail


def test_persistence_durable_warn_on_ephemeral_mode(tmp_path):
    ctx = _with_persistence(tmp_path, _EPHEMERAL_DESCRIPTOR, _CONFORMANT_COMPOSE)
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.WARN
    assert "ephemeral" in result.detail
    assert result.remedy


def test_persistence_durable_warn_relative_sqlite(tmp_path):
    ctx = _with_persistence(tmp_path, _DURABLE_DESCRIPTOR, _EPHEMERAL_COMPOSE)
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.WARN
    assert "relative sqlite" in result.detail


def test_persistence_durable_warn_no_descriptor(tmp_path):
    ctx = make_ctx(tmp_path)  # plain 5-field manifest, no [tool.sane.persistence]
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.WARN
    assert "no [tool.sane.persistence]" in result.detail


def test_persistence_durable_warn_no_named_volume(tmp_path):
    absolute_no_volume = (
        "services:\n  backend:\n    environment:\n"
        "      - DEMO_DATABASE_URL=sqlite+aiosqlite:////data/demo.db\n"
    )
    ctx = _with_persistence(tmp_path, _DURABLE_DESCRIPTOR, absolute_no_volume)
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.WARN
    assert "named-volume" in result.detail


def test_persistence_managed_db_ok_with_non_file_url(tmp_path):
    ctx = _with_persistence(tmp_path, _MANAGED_DB_DESCRIPTOR, _MANAGED_DB_COMPOSE)
    result = persistence.persistence_durable(ctx)
    assert result.status == Status.OK
    assert "managed-db" in result.detail


def test_persistence_durable_never_fails(tmp_path):
    """The persistence check is WARN-only — it must never return FAIL."""
    for descriptor, compose in (
        (_DURABLE_DESCRIPTOR, _CONFORMANT_COMPOSE),
        (_EPHEMERAL_DESCRIPTOR, _EPHEMERAL_COMPOSE),
        (_DURABLE_DESCRIPTOR, None),
    ):
        ctx = _with_persistence(tmp_path, descriptor, compose)
        assert persistence.persistence_durable(ctx).status != Status.FAIL


# --- registry run-all --------------------------------------------------------------


def test_run_all_renders_all_checks_in_order(tmp_path):
    ctx = make_ctx(tmp_path)
    results = run_all(ctx)
    assert [check.id for check, _ in results] == [
        "manifest-present",
        "manifest-schema",
        "manifest-contract",
        "plugin-compat",
        "dev-server",
        "persistence-durable",
        "secrets-template",
    ]


def test_run_all_skip_propagation_when_no_manifest(tmp_path):
    ctx = make_ctx(tmp_path, table=False)
    results = run_all(ctx)
    assert len(results) == 7
    assert results[0][1].status == Status.FAIL
    for _check, result in results[1:]:
        assert result.status == Status.FAIL
        assert "skipped: no manifest" in result.detail


# --- secrets-template ---------------------------------------------------------------


def test_secrets_template_ok_without_env(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRETS_PROVIDER=env\nSECRET_KEY=\n")
    assert secrets.secrets_template(ctx).status == Status.OK


def test_secrets_template_legacy_location_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / "config").mkdir()
    (ctx.app_root / "config" / "env.example").write_text("SECRET_KEY=\n")
    result = secrets.secrets_template(ctx)
    assert result.status == Status.WARN
    assert "config/env.example" in result.detail


def test_secrets_template_missing_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    assert secrets.secrets_template(ctx).status == Status.WARN


def test_secrets_template_env_not_ignored_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRET_KEY=\n")
    (ctx.app_root / ".gitignore").write_text("node_modules/\n")
    assert secrets.secrets_template(ctx).status == Status.WARN


def test_secrets_template_onepassword_needs_vault(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRETS_PROVIDER=env\nOP_VAULT=\n")
    (ctx.app_root / ".env").write_text("SECRETS_PROVIDER=1password\nOP_VAULT=\n")
    assert secrets.secrets_template(ctx).status == Status.WARN
    (ctx.app_root / ".env").write_text("SECRETS_PROVIDER=1password\nOP_VAULT=abc123\n")
    result = secrets.secrets_template(ctx)
    assert result.status == Status.OK
    assert "1password" in result.detail


def test_secrets_template_unknown_provider_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRETS_PROVIDER=env\n")
    (ctx.app_root / ".env").write_text("SECRETS_PROVIDER=vaultwarden\n")
    assert secrets.secrets_template(ctx).status == Status.WARN


def test_secrets_template_pinned_plugin_is_known(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRETS_PROVIDER=env\n")
    (ctx.app_root / ".env").write_text("SECRETS_PROVIDER=sops\n")
    backend = ctx.app_root / "backend"
    backend.mkdir(exist_ok=True)
    (backend / "pyproject.toml").write_text('[tool.sane.secrets]\nsops = "0.1.0"\n')
    result = secrets.secrets_template(ctx)
    assert result.status == Status.OK
    assert "pinned sops plugin" in result.detail


def test_secrets_template_unpinned_plugin_warns(tmp_path):
    ctx = make_ctx(tmp_path)
    (ctx.app_root / ".env.example").write_text("SECRETS_PROVIDER=env\n")
    (ctx.app_root / ".env").write_text("SECRETS_PROVIDER=sops\n")
    (ctx.app_root / "pyproject.toml").write_text("not = [valid toml\n")
    backend = ctx.app_root / "backend"
    backend.mkdir(exist_ok=True)
    (backend / "pyproject.toml").write_text('[tool.sane]\nname = "x"\n')
    result = secrets.secrets_template(ctx)
    assert result.status == Status.WARN
    assert "[tool.sane.secrets]" in result.remedy
