#!/usr/bin/env python3
"""Third-party licence check and notices for the sane workspace.

Standard library only (Python 3.11+). Run from anywhere in the repo:

    python3 scripts/licenses.py check     # fail on GPL or AGPL; LGPL is allowed and listed
    python3 scripts/licenses.py notices   # rewrite THIRD_PARTY_NOTICES at the repo root

Python side: pip-licenses (MIT, a dev dependency of core/backend) over the uv
workspace. `check` covers everything `uv sync --all-packages` installs, dev
tools included; `notices` covers the runtime dependencies only (a throwaway
`--no-dev` environment), since those are what ships.

Node side: `pnpm licenses list --json` (built into pnpm) in each frontend
folder. `check` covers all packages, `notices` only `--prod` ones. Run
`pnpm install --frozen-lockfile` there first.

The licence rule here is the same one the reusable workflow
.github/workflows/ci-licenses.yml applies inline (an app repo calling that
workflow cannot read this file). Change both together.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTENDS = ["core/frontend"]
NOTICES_FILE = ROOT / "THIRD_PARTY_NOTICES"
# Third-party files copied into Sane's own tree (data and code): (the file or
# folder, its licence file, the licence). Each licence file starts with where
# the files came from.
BUNDLED_DATA = [
    (
        "core/backend/sane_core/auth/data/common_passwords.txt",
        "core/backend/sane_core/auth/data/common_passwords.LICENSE",
        "MIT",
    ),
    (
        "core/backend/sane_core/alembic/sql/procrastinate_3.12.0_schema.sql",
        "core/backend/sane_core/alembic/sql/procrastinate_3.12.0_schema.LICENSE",
        "MIT",
    ),
    (
        "core/ui/src/components/ui/",
        "core/ui/src/components/ui/shadcn.LICENSE",
        "MIT",
    ),
    (
        "cli/sane_cli/templates/speckit/ and the .specify/ folders",
        "cli/sane_cli/templates/speckit/LICENSE.spec-kit",
        "MIT",
    ),
]
PIP_LICENSES = ["uv", "run", "--frozen", "--package", "sane-core", "pip-licenses"]

# --- licence rule (keep in step with .github/workflows/ci-licenses.yml) -----

OK, LGPL, UNKNOWN, GPL = 0, 1, 2, 3
_AGPL = re.compile(r"affero|\bagpl", re.I)
_LGPL = re.compile(r"\blgpl|lesser general public|library general public", re.I)
_GPL = re.compile(r"\bgpl|general public licen[cs]e", re.I)
_NONE = {"", "unknown", "none", "unlicensed", "see license", "other/proprietary license"}


def _term(text: str) -> int:
    t = text.strip(" ()\t\n")
    if _AGPL.search(t):
        return GPL
    if _LGPL.search(t):
        return LGPL
    if _GPL.search(t):
        return GPL
    return UNKNOWN if t.lower() in _NONE else OK


def classify(license_field: str) -> int:
    """OK, LGPL, UNKNOWN or GPL (GPL covers AGPL) for one package's licence string.

    pip-licenses joins the licence it found in each place with "; "; every
    one of those must pass. Within an SPDX expression (upper-case OR and AND,
    so a classifier like "GNU Library or Lesser ..." stays whole), "A OR B" passes
    if either side does (we may pick that one) and "A AND B" takes the worse.
    A full licence text is judged by its title, since the GPL text itself
    names the LGPL and AGPL further down.
    """
    field = license_field or ""
    if "\n" in field or len(field) > 200:
        return _term(" ".join(field.split())[:200])
    parts = [p for p in field.split(";") if p.strip()] or [""]
    verdicts = []
    for part in parts:
        alternatives = re.split(r"\s+OR\s+", part.replace("(", " ").replace(")", " "))
        verdicts.append(
            min(max(_term(t) for t in re.split(r"\s+AND\s+", alt)) for alt in alternatives)
        )
    known = [v for v in verdicts if v != UNKNOWN]
    return max(known) if known else UNKNOWN


def mentions_gpl(license_field: str) -> bool:
    return bool(_GPL.search(license_field or "") or _AGPL.search(license_field or ""))


# --- collecting -------------------------------------------------------------


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(  # noqa: S603 - fixed argument lists, no shell
        cmd, cwd=cwd, env=env, check=False, capture_output=True, text=True
    )
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        sys.exit(f"licenses: `{' '.join(cmd)}` failed in {cwd}")
    return result.stdout


def own_python_packages() -> list[str]:
    """The workspace's own packages, which pip-licenses would otherwise list."""
    root = tomllib.loads((ROOT / "pyproject.toml").read_text())
    names = [root["project"]["name"]]
    for member in root["tool"]["uv"]["workspace"]["members"]:
        names.append(
            tomllib.loads((ROOT / member / "pyproject.toml").read_text())["project"]["name"]
        )
    return names


def python_packages(python: str | None = None) -> list[dict]:
    cmd = [*PIP_LICENSES, "--from=mixed", "--format=json", "--with-urls"]
    if python:
        cmd.append(f"--python={python}")
    cmd += ["--ignore-packages", *own_python_packages()]
    rows = json.loads(_run(cmd, ROOT))
    return [
        {
            "ecosystem": "python",
            "name": r["Name"],
            "version": r["Version"],
            "license": _tidy(r["License"]),
            "url": r.get("URL", ""),
        }
        for r in rows
    ]


def _tidy(license_field: str) -> str:
    """pip-licenses joins what it finds with "; " in no fixed order; sort it."""
    if "\n" in license_field or len(license_field) > 200:
        return license_field
    return "; ".join(sorted({p.strip() for p in license_field.split(";") if p.strip()}))


def node_packages(folder: str, prod: bool) -> list[dict]:
    path = ROOT / folder
    if not (path / "node_modules").is_dir():
        sys.exit(
            f"licenses: {folder}/node_modules is missing; run `pnpm install --frozen-lockfile` there"
        )
    cmd = ["pnpm", "licenses", "list", "--json"] + (["--prod"] if prod else [])
    out = _run(cmd, path).strip()
    data = json.loads(out) if out else {}
    rows = []
    for license_name, packages in data.items():
        for p in packages:
            for i, version in enumerate(p.get("versions", [])):
                paths = p.get("paths", [])
                rows.append(
                    {
                        "ecosystem": f"node ({folder})",
                        "name": p["name"],
                        "version": version,
                        "license": p.get("license") or license_name,
                        "url": p.get("homepage") or "",
                        "path": paths[i] if i < len(paths) else (paths[0] if paths else ""),
                    }
                )
    return rows


# --- check ------------------------------------------------------------------


def report(rows: list[dict], ignore: set[str]) -> int:
    failed, lgpl, unknown, picked = [], [], [], []
    for r in sorted(rows, key=lambda r: (r["ecosystem"], r["name"].lower(), r["version"])):
        if r["name"] in ignore:
            continue
        verdict = classify(r["license"])
        line = f"  {r['ecosystem']:<22} {r['name']} {r['version']}: {' '.join(r['license'].split())[:120]}"
        if verdict == GPL:
            failed.append(line)
        elif verdict == LGPL:
            lgpl.append(line)
        elif verdict == UNKNOWN:
            unknown.append(line)
        elif mentions_gpl(r["license"]):
            picked.append(line)
    print(f"Checked {len(rows)} third-party packages.")
    for title, lines in (
        ("LGPL (allowed)", lgpl),
        ("Dual-licensed; a non-GPL option is available", picked),
        ("No licence found (warning; check by hand)", unknown),
        ("GPL or AGPL (not allowed)", failed),
    ):
        if lines:
            print(f"\n{title}:")
            print("\n".join(lines))
    if failed:
        print(f"\n{len(failed)} package(s) are GPL or AGPL licensed; Sane is Apache-2.0.")
        return 1
    print("\nNo GPL or AGPL licences.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    _run(["uv", "sync", "--frozen", "--all-packages", "--quiet"], ROOT)
    rows = python_packages()
    for folder in FRONTENDS:
        rows += node_packages(folder, prod=False)
    return report(rows, set(args.ignore))


# --- notices ----------------------------------------------------------------

_LICENSE_FILES = r"(^|/)(LICEN[CS]E|COPYING|NOTICE)[^/]*$"
_PY_TEXTS = r"""
import importlib.metadata as m, json, re, sys
pat = re.compile(sys.argv[1], re.I)
out = {}
for d in m.distributions():
    files = [f for f in (d.files or []) if pat.search(str(f))]
    meta = [f for f in files if ".dist-info/" in str(f)]
    texts = []
    for f in sorted(meta or [f for f in files if str(f).count("/") <= 1], key=str):
        try:
            texts.append([f.name, f.locate().read_bytes().decode("utf-8", "replace")])
        except OSError:
            pass
    out[re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower()] = texts
print(json.dumps(out))
"""


def _node_texts(path: str) -> list[list[str]]:
    folder = Path(path)
    if not folder.is_dir():
        return []
    texts = []
    for f in sorted(folder.iterdir()):
        if f.is_file() and re.search(_LICENSE_FILES, f.name, re.I):
            texts.append([f.name, f.read_text(encoding="utf-8", errors="replace")])
    return texts


def _block(r: dict, texts: list[list[str]], seen: dict[str, str]) -> str:
    """One package's entry. A text already printed is referred to, not repeated."""
    lines = [
        "-" * 78,
        f"{r['name']} {r['version']}",
        f"License: {' '.join(r['license'].split())[:200]}",
    ]
    if r["url"] and r["url"] != "UNKNOWN":
        lines.append(f"URL: {r['url']}")
    if not texts:
        lines.append("(The package ships no licence or notice file.)")
    for name, text in texts:
        body = "\n".join(line.rstrip() for line in text.strip("\n").splitlines())
        if body in seen:
            lines += ["", f"[{name}] Same text as {seen[body]} above."]
        else:
            seen[body] = f"{r['name']} {r['version']}"
            lines += ["", f"[{name}]", body]
    return "\n".join(lines) + "\n"


def cmd_notices(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        venv = Path(tmp) / "venv"
        env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(venv)}
        _run(
            [
                "uv",
                "sync",
                "--frozen",
                "--all-packages",
                "--no-dev",
                "--no-install-workspace",
                "--quiet",
            ],
            ROOT,
            env,
        )
        python = str(venv / "bin" / "python")
        py_rows = python_packages(python)
        py_texts = json.loads(_run([python, "-c", _PY_TEXTS, _LICENSE_FILES], ROOT))
    node_rows = []
    for folder in FRONTENDS:
        node_rows += node_packages(folder, prod=True)

    if report(py_rows + node_rows, set(args.ignore)) != 0:
        return 1

    out = [
        "THIRD-PARTY NOTICES",
        "",
        "Sane is licensed under the Apache License 2.0 (see LICENSE and NOTICE).",
        "It depends on the third-party packages below, each under its own",
        "licence. This file lists the runtime dependencies of the Python",
        "workspace (cli, core/backend, plugins/maps) and the production",
        "dependencies of core/frontend, with the licence and notice files each",
        "package ships, and the third-party files (data and code) Sane bundles.",
        "",
        "Written by `python3 scripts/licenses.py notices`. Do not edit by hand.",
        "",
    ]
    sections = (
        (
            "Python packages",
            py_rows,
            lambda r: py_texts.get(re.sub(r"[-_.]+", "-", r["name"]).lower(), []),
        ),
        ("Node packages (core/frontend)", node_rows, lambda r: _node_texts(r.get("path", ""))),
    )
    seen: dict[str, str] = {}
    for title, section_rows, texts in sections:
        rows = sorted(
            (r for r in section_rows if r["name"] not in args.ignore),
            key=lambda r: (r["name"].lower(), r["version"]),
        )
        out += ["=" * 78, f"{title} ({len(rows)})", "=" * 78, ""]
        out += [
            f"  {r['name']} {r['version']}  {' '.join(r['license'].split())[:60]}" for r in rows
        ]
        out.append("")
        out += [_block(r, texts(r), seen) for r in rows]
    out += ["=" * 78, f"Bundled third-party files ({len(BUNDLED_DATA)})", "=" * 78, ""]
    out += [f"  {data}  {licence}" for data, _notice, licence in BUNDLED_DATA]
    out.append("")
    for data, notice, _licence in BUNDLED_DATA:
        out += ["-" * 78, data, "", (ROOT / notice).read_text().rstrip("\n"), ""]
    text = "\n".join(out).rstrip("\n") + "\n"

    target = Path(args.output) if args.output else NOTICES_FILE
    if args.check:
        current = target.read_text() if target.exists() else ""
        if current != text:
            print(f"\n{target} is out of date; run `python3 scripts/licenses.py notices`.")
            return 1
        print(f"\n{target} is up to date.")
        return 0
    target.write_text(text)
    print(f"\nWrote {target} ({len(text) // 1024} KiB).")
    return 0


def main() -> int:
    if not shutil.which("uv"):
        sys.exit("licenses: uv is not on PATH")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="NAME",
        help="skip a package by name (repeatable); say why in the commit",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="fail on GPL or AGPL licences")
    notices = sub.add_parser("notices", help="write THIRD_PARTY_NOTICES")
    notices.add_argument("--output", help="write here instead of THIRD_PARTY_NOTICES")
    notices.add_argument("--check", action="store_true", help="fail if the file is out of date")
    args = parser.parse_args()
    return cmd_check(args) if args.command == "check" else cmd_notices(args)


if __name__ == "__main__":
    sys.exit(main())
