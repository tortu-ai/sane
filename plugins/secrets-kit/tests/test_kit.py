"""The kit passes a provider that keeps values in memory and fails leaky ones."""

from __future__ import annotations

import logging
import subprocess
import sys

import pytest

from sane_secrets_kit import Key, assert_conformant, make_canary

KEYS = [Key("API_KEY"), Key("OTHER", optional=True)]


class Good:
    name = "good"
    api = 1
    writes_to_disk = False

    def __init__(self, canary: str):
        self.canary = canary

    def references(self, keys, settings):
        return {k.key: f"vault/{k.key}" for k in keys}

    def check(self, keys, settings):
        subprocess.run([sys.executable, "-c", "pass"], check=True)
        return []

    def launch(self, keys, settings, command):
        return {k.key: self.canary for k in keys}, ["wrapper", "--", *command]


def test_good_provider_passes(tmp_path):
    canary = make_canary()
    records = assert_conformant(
        Good(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path]
    )
    assert records["check"].spawned


def test_canaries_differ():
    assert make_canary() != make_canary()


def test_hint_reads_a_prefix():
    key = Key("A", hints=["optional", "bws: 1234", "op: item/field"])
    assert key.hint("bws") == "1234"
    assert key.op_hint == "item/field"
    assert key.hint("gsm") == ""


@pytest.mark.parametrize(
    ("member", "leak", "where"),
    [
        ("launch", "argv", "a command line"),
        ("launch", "command", "the command it returns"),
        ("check", "log", "a log record"),
        ("check", "print", "stderr"),
        ("check", "result", "its result"),
        ("references", "result", "its result"),
    ],
)
def test_leaks_fail(tmp_path, member, leak, where):
    canary = make_canary()

    class Leaky(Good):
        def references(self, keys, settings):
            if member == "references":
                return {"API_KEY": canary}
            return super().references(keys, settings)

        def check(self, keys, settings):
            if member == "check" and leak == "log":
                logging.getLogger("leaky").warning("value %s", canary)
            if member == "check" and leak == "print":
                print(canary, file=sys.stderr)
            if member == "check" and leak == "result":
                return [canary]
            return []

        def launch(self, keys, settings, command):
            if leak == "argv":
                subprocess.run([sys.executable, "-c", "pass", canary], check=True)
            if leak == "command":
                return {}, ["wrapper", canary, "--", *command]
            return super().launch(keys, settings, command)

    with pytest.raises(AssertionError, match=where):
        assert_conformant(Leaky(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path])


def test_written_file_fails(tmp_path):
    canary = make_canary()

    class Writer(Good):
        def launch(self, keys, settings, command):
            (tmp_path / "cache.txt").write_text(canary)
            return super().launch(keys, settings, command)

    with pytest.raises(AssertionError, match="written to"):
        assert_conformant(Writer(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path])


def test_ignored_state_folder_may_hold_it(tmp_path):
    canary = make_canary()
    state = tmp_path / "fake-state"
    state.mkdir()

    class Fake(Good):
        def launch(self, keys, settings, command):
            (state / "stdin.txt").write_text(canary)
            return super().launch(keys, settings, command)

    assert_conformant(
        Fake(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path], ignore=[state]
    )


def test_a_provider_that_fetches_nothing_fails(tmp_path):
    canary = make_canary()

    class Empty(Good):
        def launch(self, keys, settings, command):
            return {}, list(command)

    with pytest.raises(AssertionError, match="stand-in value"):
        assert_conformant(Empty(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path])
    assert_conformant(
        Empty(canary), keys=KEYS, settings={}, canary=canary, watch=[tmp_path], expect_values=False
    )


def test_references_must_not_spawn(tmp_path):
    canary = make_canary()

    class Spawner(Good):
        def references(self, keys, settings):
            subprocess.run([sys.executable, "-c", "pass"], check=True)
            return {}

    with pytest.raises(AssertionError, match="must not run anything"):
        assert_conformant(Spawner(canary), keys=KEYS, settings={}, canary=canary)


def test_optional_members_are_checked(tmp_path):
    canary = make_canary()

    class Full(Good):
        def resolve(self, refs, settings):
            return dict.fromkeys(refs, canary)

        def list(self, settings):
            return [{"name": "API_KEY", "updated": "2026-12-10"}]

        def store(self, name, value, settings):
            subprocess.run(
                [sys.executable, "-c", "import sys; sys.stdin.read()"],
                input=value,
                text=True,
                check=True,
            )

    records = assert_conformant(
        Full(canary), keys=KEYS, settings={}, canary=canary, store_name="API_KEY"
    )
    assert set(records) == {"references", "check", "launch", "resolve", "list", "store"}

    class LeakyStore(Full):
        def store(self, name, value, settings):
            subprocess.run([sys.executable, "-c", "pass", value], check=True)

    with pytest.raises(AssertionError, match="during store"):
        assert_conformant(
            LeakyStore(canary), keys=KEYS, settings={}, canary=canary, store_name="API_KEY"
        )
