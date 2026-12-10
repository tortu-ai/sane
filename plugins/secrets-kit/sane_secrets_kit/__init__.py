"""Conformance kit for Sane secrets providers (interface version 1).

A provider passes when a canary value it fetches never shows up where a value
must not go: a command line (its own subprocesses or the command it hands
back), log records, stdout or stderr, the output of ``check()``,
``references()`` or ``list()``, or a file written under the test's folders.

Use it from a provider's own tests, with stand-in CLIs that hand back the
canary instead of a real secret::

    from sane_secrets_kit import Key, assert_conformant, make_canary

    def test_conformant(tmp_path, monkeypatch):
        canary = make_canary()
        ...  # fake CLI on PATH that returns the canary
        assert_conformant(MyProvider(), keys=[Key("API_KEY")], settings={...},
                          canary=canary, watch=[tmp_path], ignore=[state_dir])

The kit never needs a real credential and must never be given one.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import secrets
import subprocess
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "OPTIONAL",
    "REQUIRED",
    "Key",
    "Recorder",
    "assert_conformant",
    "make_canary",
    "recording",
]

REQUIRED = ("references", "launch", "check")
OPTIONAL = ("resolve", "list", "store", "retire")


def make_canary() -> str:
    """A fresh value that can't appear anywhere by chance."""
    return f"sane-canary-{secrets.token_hex(12)}"


@dataclass
class Key:
    """A template key, shaped like the runner's own ``Entry``."""

    key: str
    value: str = ""
    optional: bool = False
    setting: bool = False
    hints: list[str] = field(default_factory=list)

    @property
    def op_hint(self) -> str:
        return self.hint("op")

    def hint(self, prefix: str) -> str:
        for h in self.hints:
            name, sep, rest = h.partition(":")
            if sep and name.strip() == prefix:
                return rest.strip()
        return ""


@dataclass
class Recorder:
    """What a provider did while the kit watched."""

    argv: list[list[str]] = field(default_factory=list)
    env: list[dict[str, str]] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    stdout: str = ""
    stderr: str = ""

    @property
    def spawned(self) -> bool:
        return bool(self.argv)

    def texts(self) -> Iterator[tuple[str, str]]:
        """(where, text) pairs a value must never reach."""
        for args in self.argv:
            yield "a command line", " ".join(args)
        for line in self.logs:
            yield "a log record", line
        yield "stdout", self.stdout
        yield "stderr", self.stderr


class _ListHandler(logging.Handler):
    def __init__(self, sink: list[str]):
        super().__init__(level=logging.DEBUG)
        self.sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        with contextlib.suppress(Exception):
            self.sink.append(record.getMessage())


@contextlib.contextmanager
def recording() -> Iterator[Recorder]:
    """Record subprocess command lines, log records, stdout and stderr."""
    rec = Recorder()
    real_init = subprocess.Popen.__init__

    def spy_init(self, args, *a, **kw):
        argv = (
            [str(args)] if isinstance(args, (str, bytes, os.PathLike)) else [str(x) for x in args]
        )
        rec.argv.append(argv)
        rec.env.append(dict(kw.get("env") or {}))
        return real_init(self, args, *a, **kw)

    handler = _ListHandler(rec.logs)
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    out, err = io.StringIO(), io.StringIO()
    subprocess.Popen.__init__ = spy_init  # type: ignore[method-assign]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            yield rec
    finally:
        subprocess.Popen.__init__ = real_init  # type: ignore[method-assign]
        root.removeHandler(handler)
        root.setLevel(old_level)
        rec.stdout, rec.stderr = out.getvalue(), err.getvalue()


def _files(roots: Iterable[Path], ignore: Sequence[Path]) -> dict[Path, float]:
    found: dict[Path, float] = {}
    skip = [p.resolve() for p in ignore]
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            resolved = path.resolve()
            if path.is_file() and not any(resolved.is_relative_to(s) for s in skip):
                found[resolved] = path.stat().st_mtime_ns
    return found


def _fail(member: str, where: str) -> None:
    raise AssertionError(f"conformance: the canary value reached {where} during {member}()")


def _assert_clean(member: str, rec: Recorder, canary: str, *extra: tuple[str, str]) -> None:
    for where, text in (*rec.texts(), *extra):
        if canary in text:
            _fail(member, where)


def assert_conformant(
    provider,
    *,
    keys: Sequence[Key],
    settings: dict[str, str],
    canary: str,
    command: Sequence[str] = ("app", "--serve"),
    watch: Sequence[Path] = (),
    ignore: Sequence[Path] = (),
    expect_values: bool = True,
    store_name: str | None = None,
) -> dict[str, Recorder]:
    """Run every member *provider* has and fail if *canary* leaks.

    *watch* are folders where a written file must not hold the canary (the app
    root, a fake HOME); *ignore* are folders inside them that the stand-in CLIs
    use for their own state. With *expect_values*, ``launch()`` (or
    ``resolve()``) must actually produce the canary somewhere, so a provider
    that silently fetches nothing doesn't pass.
    """
    # The shape of interface version 1.
    assert isinstance(getattr(provider, "name", None), str) and provider.name, "name must be set"
    assert getattr(provider, "api", None) == 1, "api must be 1"
    assert isinstance(getattr(provider, "writes_to_disk", None), bool), (
        "writes_to_disk must be a bool"
    )
    for member in REQUIRED:
        assert callable(getattr(provider, member, None)), f"{member}() is required"
    assert isinstance(tuple(getattr(provider, "settings_keys", ())), tuple)

    records: dict[str, Recorder] = {}
    before = _files(watch, ignore)

    with recording() as rec:
        refs = provider.references(keys=list(keys), settings=dict(settings))
    records["references"] = rec
    assert isinstance(refs, dict), "references() returns a dict"
    assert set(refs) <= {k.key for k in keys}, "references() names only the keys it was given"
    assert not rec.spawned, "references() must not run anything (no network, no values)"
    _assert_clean("references", rec, canary, *(("its result", str(v)) for v in refs.values()))

    with recording() as rec:
        problems = provider.check(keys=list(keys), settings=dict(settings))
    records["check"] = rec
    assert isinstance(problems, list) and all(isinstance(p, str) for p in problems), (
        "check() returns a list of strings"
    )
    _assert_clean("check", rec, canary, *(("its result", p) for p in problems))

    with recording() as rec:
        env, new_command = provider.launch(
            keys=list(keys), settings=dict(settings), command=list(command)
        )
    records["launch"] = rec
    assert isinstance(env, dict), "launch() returns (env, command)"
    new_command = [str(x) for x in new_command]
    assert list(command) == new_command[-len(command) :], "launch() keeps the command at the end"
    _assert_clean("launch", rec, canary, ("the command it returns", " ".join(new_command)))
    produced = any(canary in str(v) for v in env.values())

    if callable(getattr(provider, "resolve", None)):
        refs = provider.references(keys=list(keys), settings=dict(settings))
        with recording() as rec:
            values = provider.resolve(refs, settings=dict(settings))
        records["resolve"] = rec
        assert isinstance(values, dict), "resolve() returns a dict"
        _assert_clean("resolve", rec, canary)
        produced = produced or any(canary in str(v) for v in values.values())

    if expect_values:
        assert produced, "neither launch() nor resolve() produced the stand-in value"

    if callable(getattr(provider, "list", None)):
        with recording() as rec:
            items = provider.list(settings=dict(settings))
        records["list"] = rec
        _assert_clean("list", rec, canary, ("its result", repr(items)))

    if callable(getattr(provider, "store", None)) and store_name:
        with recording() as rec:
            provider.store(store_name, canary, settings=dict(settings))
        records["store"] = rec
        _assert_clean("store", rec, canary)

    after = _files(watch, ignore)
    for path, mtime in after.items():
        if before.get(path) != mtime:
            with contextlib.suppress(OSError, UnicodeDecodeError):
                if canary in path.read_text(encoding="utf-8", errors="ignore"):
                    raise AssertionError(f"conformance: the canary value was written to {path}")
    return records
