from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from sane_secrets_kit import make_canary

FAKE_BIN = Path(__file__).parent / "fake-bin"

ENCRYPTED = """API_KEY=ENC[AES256_GCM,data:xxxx,type:str]
DATABASE_PASSWORD=ENC[AES256_GCM,data:yyyy,type:str]
sops_age__list_0__map_recipient=age1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
sops_version=3.10.2
"""


@pytest.fixture
def app(tmp_path, monkeypatch):
    """An app root with an encrypted file, a fake sops and an age key outside it."""
    root = tmp_path / "app"
    root.mkdir()
    (root / "secrets.enc.env").write_text(ENCRYPTED)
    state = tmp_path / "fake-state"
    state.mkdir()
    canary = make_canary()
    (state / "values.json").write_text(
        json.dumps({"API_KEY": canary, "DATABASE_PASSWORD": canary + "-db", "EXTRA": "x"})
    )
    home = tmp_path / "home"
    key = home / ".config" / "sops" / "age" / "keys.txt"
    key.parent.mkdir(parents=True)
    key.write_text("# stand-in, not a real key\nAGE-SECRET-KEY-STANDIN\n")
    key.chmod(0o600)
    monkeypatch.setenv("PATH", f"{FAKE_BIN}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("SANE_FAKE_STATE", str(state))
    monkeypatch.setenv("HOME", str(home))
    for var in ("SOPS_AGE_KEY", "SOPS_AGE_KEY_FILE", "SOPS_AGE_KEY_CMD", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(var, raising=False)
    return {"root": root, "state": state, "canary": canary, "home": home, "key": key}


def calls(state: Path) -> list[dict]:
    path = state / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
