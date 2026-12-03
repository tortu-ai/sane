"""Locate a backend app's ENTRYPOINT package — the module that owns ``main.py``
and is run as ``uvicorn <package>.main:app``.

sane boot must NOT assume ``backend/app/``. Greenfield sane apps use ``app/``,
but migrated fleet apps use a NAMED package (F6 standard — CareerForge:
``backend/cf/main.py``, ``[tool.hatch...].packages=["cf"]``,
``[tool.sane].app_prefix="cf"``, ``uvicorn cf.main:app``). Hardcoding ``app/``
made the CF migrate carry 0/12 routers, leave middleware live, and write an
orphan shim at an unused path — while the sweep falsely greened. This module
resolves the real package deterministically, and returns None (never a guess)
when it cannot — the caller fails closed.

Resolution order (first hit whose ``<package>/main.py`` exists wins):

1. the caller's ``app_prefix`` (sane boot's own interview answer);
2. ``[tool.sane].app_prefix`` in ``backend/pyproject.toml``;
3. ``[tool.hatch.build.targets.wheel].packages``;
4. ``[project.scripts]`` targets (the uvicorn ``module:attr`` module);
5. fallback: scan ``backend/*/main.py`` for the UNIQUE module that defines a
   FastAPI app (``create_sane_app`` or a module-scope ``FastAPI(``). Zero or
   multiple matches → None (do not guess).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError


@dataclass(frozen=True)
class Entrypoint:
    """A located backend entrypoint package."""

    package: str  # module name for `uvicorn <package>.main:app`
    package_dir: Path  # e.g. <backend>/cf
    main_path: Path  # <package_dir>/main.py
    source: str  # how it was resolved (audit)

    @property
    def run_command(self) -> str:
        return f"uvicorn {self.package}.main:app"


def _load(pyproject: Path):
    try:
        return tomlkit.parse(pyproject.read_text(encoding="utf-8"))
    except (OSError, TOMLKitError, UnicodeDecodeError):
        return None


def _nested(doc, *keys):
    cur = doc
    for key in keys:
        if cur is None:
            return None
        try:
            cur = cur.get(key)
        except AttributeError:
            return None
    return cur


def _pyproject_candidates(doc) -> list[tuple[str, str]]:
    """(package-path, source) candidates from pyproject, in priority order."""
    out: list[tuple[str, str]] = []
    if doc is None:
        return out

    prefix = _nested(doc, "tool", "sane", "app_prefix")
    if isinstance(prefix, str) and prefix:
        out.append((prefix, "tool.sane.app_prefix"))

    packages = _nested(doc, "tool", "hatch", "build", "targets", "wheel", "packages")
    if isinstance(packages, (list, tuple)):
        for pkg in packages:
            if isinstance(pkg, str) and pkg:
                out.append((pkg, "tool.hatch.packages"))

    scripts = _nested(doc, "project", "scripts")
    if hasattr(scripts, "values"):
        for target in scripts.values():
            if isinstance(target, str) and ":" in target:
                module = target.split(":", 1)[0]
                top = module.split(".", 1)[0]
                if top:
                    out.append((top, "project.scripts"))
    return out


def _fastapi_call_name(value: ast.expr | None) -> str | None:
    """The callee name if *value* is a call (``FastAPI(...)`` → ``FastAPI``)."""
    if isinstance(value, ast.Call):
        func = value.func
        return func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
    return None


def _defines_app(main_path: Path) -> bool:
    """True when *main_path* boots a FastAPI app.

    Matches a ``create_sane_app(...)`` call or a module-scope ``FastAPI(...)``
    bound by a plain OR annotated assignment (``app: FastAPI = FastAPI()`` —
    a common idiom the plain-Assign check missed).
    """
    try:
        text = main_path.read_text(encoding="utf-8")
    except OSError:
        return False
    if "create_sane_app(" in text:
        return True
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if _fastapi_call_name(value) == "FastAPI":
            return True
    return False


def references_create_sane_app(source: str) -> bool:
    """True when *source* wires ``create_sane_app`` via a real import or call NODE.

    AST-based, never a substring scan (the silent-skip P1 fix): a
    ``create_sane_app`` occurrence inside a comment, docstring, or string literal
    does NOT count — only an actual ``from ... import create_sane_app`` (aliased
    or not) or a ``create_sane_app(...)`` / ``mod.create_sane_app(...)`` call
    node. A file that cannot be parsed is treated as NOT wired (fail closed).
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if any(alias.name == "create_sane_app" for alias in node.names):
                return True
        elif isinstance(node, ast.Import):
            if any(alias.name.split(".")[-1] == "create_sane_app" for alias in node.names):
                return True
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "create_sane_app":
                return True
            if isinstance(func, ast.Attribute) and func.attr == "create_sane_app":
                return True
    return False


def _scan(backend_dir: Path) -> Entrypoint | None:
    """Unique ``backend/*/main.py`` that defines an app — else None (no guess)."""
    if not backend_dir.is_dir():
        return None
    matches: list[Path] = []
    for child in sorted(backend_dir.iterdir()):
        if not child.is_dir():
            continue
        main_path = child / "main.py"
        if main_path.is_file() and _defines_app(main_path):
            matches.append(child)
    if len(matches) == 1:
        pkg_dir = matches[0]
        return Entrypoint(pkg_dir.name, pkg_dir, pkg_dir / "main.py", "scan")
    return None


def resolve_entrypoint(backend_dir: Path, *, app_prefix: str | None = None) -> Entrypoint | None:
    """Resolve the backend entrypoint package, or None if it can't be pinned."""
    doc = _load(backend_dir / "pyproject.toml")

    candidates: list[tuple[str, str]] = []
    if app_prefix:
        candidates.append((app_prefix, "app_prefix"))
    candidates.extend(_pyproject_candidates(doc))

    seen: set[str] = set()
    for pkg_path, source in candidates:
        main_path = backend_dir / pkg_path / "main.py"
        key = str(main_path)
        if key in seen:
            continue
        seen.add(key)
        # SF-2 (CF lesson: verify, don't assume the path). A declared package
        # only wins if its main.py actually defines a FastAPI app — otherwise
        # fall through to the next candidate / the scan.
        if main_path.is_file() and _defines_app(main_path):
            pkg_dir = backend_dir / pkg_path
            return Entrypoint(Path(pkg_path).name, pkg_dir, main_path, source)

    return _scan(backend_dir)
