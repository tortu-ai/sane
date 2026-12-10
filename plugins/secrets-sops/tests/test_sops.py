"""The sops provider, against a stand-in sops CLI (no real keys anywhere)."""

from __future__ import annotations

import json
import os
import sys

import pytest

from sane_secrets_kit import Key, assert_conformant
from sane_secrets_sops import SopsProvider, _sops_age_key_file

from .conftest import calls

KEYS = [Key("API_KEY"), Key("DATABASE_PASSWORD"), Key("RESEND_API_KEY", optional=True)]


def settings(app, **extra):
    return {"SECRETS_ROOT": str(app["root"]), **extra}


def test_conformant(app):
    records = assert_conformant(
        SopsProvider(),
        keys=KEYS,
        settings=settings(app),
        canary=app["canary"],
        watch=[app["root"], app["home"]],
        ignore=[app["state"]],
        store_name="API_KEY",
    )
    assert records["store"].spawned
    stored = [c for c in calls(app["state"]) if c["argv"][0] == "set"]
    assert json.loads(stored[-1]["stdin"]) == app["canary"]
    assert app["canary"] not in " ".join(stored[-1]["argv"])


def test_launch_hands_over_only_the_listed_keys(app):
    env, command = SopsProvider().launch(keys=KEYS, settings=settings(app), command=["run", "it"])
    assert command == ["run", "it"]
    assert env == {"API_KEY": app["canary"], "DATABASE_PASSWORD": app["canary"] + "-db"}
    assert "EXTRA" not in env


def test_launch_names_missing_required_keys(app, capsys):
    keys = [*KEYS, Key("SECRET_KEY")]
    SopsProvider().launch(keys=keys, settings=settings(app), command=["x"])
    assert "SECRET_KEY" in capsys.readouterr().err


def test_check_ready(app):
    assert SopsProvider().check(keys=KEYS, settings=settings(app)) == []


def test_check_names_missing_keys_without_decrypting(app):
    problems = SopsProvider().check(keys=[*KEYS, Key("SECRET_KEY")], settings=settings(app))
    assert problems == ["not in secrets.enc.env: SECRET_KEY"]
    assert not [c for c in calls(app["state"]) if c["argv"][0] == "decrypt"]


def test_check_without_sops(app):
    provider = SopsProvider(which=lambda _: None)
    assert "sops CLI" in provider.check(keys=KEYS, settings=settings(app))[0]
    with pytest.raises(SystemExit, match="sops CLI"):
        provider.launch(keys=KEYS, settings=settings(app), command=["x"])


def test_check_without_the_file(app):
    problems = SopsProvider().check(keys=KEYS, settings=settings(app, SOPS_FILE="other.enc.env"))
    assert "no encrypted file" in problems[0]
    with pytest.raises(SystemExit, match="no "):
        SopsProvider().launch(
            keys=KEYS, settings=settings(app, SOPS_FILE="other.enc.env"), command=["x"]
        )


def test_check_refuses_a_plain_file(app):
    (app["root"] / "plain.env").write_text("API_KEY=value\n")
    problems = SopsProvider().check(keys=KEYS, settings=settings(app, SOPS_FILE="plain.env"))
    assert "isn't encrypted" in problems[0]


def test_check_flags_a_missing_age_key(app):
    app["key"].unlink()
    problems = SopsProvider().check(keys=KEYS, settings=settings(app))
    assert "no age key" in problems[0]


def test_sops_age_key_counts_as_a_key(app, monkeypatch):
    app["key"].unlink()
    monkeypatch.setenv("SOPS_AGE_KEY", "AGE-SECRET-KEY-STANDIN")
    assert SopsProvider().check(keys=KEYS, settings=settings(app)) == []


def test_check_flags_a_key_inside_the_app(app, monkeypatch):
    inside = app["root"] / "keys.txt"
    inside.write_text("stand-in")
    inside.chmod(0o600)
    monkeypatch.setenv("SOPS_AGE_KEY_FILE", str(inside))
    problems = SopsProvider().check(keys=KEYS, settings=settings(app))
    assert any("inside the app folder" in p for p in problems)


@pytest.mark.skipif(os.name != "posix", reason="file modes")
def test_check_flags_a_readable_key(app):
    app["key"].chmod(0o644)
    problems = SopsProvider().check(keys=KEYS, settings=settings(app))
    assert any("chmod 600" in p for p in problems)


def test_decrypt_failure(app, monkeypatch):
    monkeypatch.setenv("SANE_FAKE_FAIL", "1")
    problems = SopsProvider().check(keys=KEYS, settings=settings(app))
    assert "couldn't decrypt" in problems[0]
    with pytest.raises(SystemExit, match="couldn't decrypt"):
        SopsProvider().launch(keys=KEYS, settings=settings(app), command=["x"])
    with pytest.raises(RuntimeError, match="couldn't set"):
        SopsProvider().store("API_KEY", "v", settings=settings(app))


def test_references_and_list(app):
    provider = SopsProvider()
    refs = provider.references(keys=KEYS, settings=settings(app))
    assert refs["API_KEY"].endswith("secrets.enc.env#API_KEY")
    assert [i["name"] for i in provider.list(settings(app))] == ["API_KEY", "DATABASE_PASSWORD"]
    assert provider.list(settings(app, SOPS_FILE="none.env")) == []
    assert provider.resolve(refs, settings(app))["API_KEY"] == app["canary"]


def test_absolute_sops_file(app):
    path = app["root"] / "secrets.enc.env"
    assert SopsProvider().path({"SOPS_FILE": str(path)}) == path


@pytest.mark.parametrize(
    ("environ", "platform", "tail"),
    [
        ({"SOPS_AGE_KEY_FILE": "/k/keys.txt"}, "linux", "/k/keys.txt"),
        ({"XDG_CONFIG_HOME": "/x", "HOME": "/h"}, "linux", "/x/sops/age/keys.txt"),
        ({"HOME": "/h"}, "linux", "/h/.config/sops/age/keys.txt"),
        ({"HOME": "/h"}, "darwin", "/h/Library/Application Support/sops/age/keys.txt"),
        ({"HOME": "/h", "APPDATA": "/a"}, "win32", "/a/sops/age/keys.txt"),
    ],
)
def test_age_key_location(monkeypatch, environ, platform, tail):
    monkeypatch.setattr(sys, "platform", platform)
    assert _sops_age_key_file(environ).as_posix() == tail
