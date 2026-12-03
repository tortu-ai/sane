"""Validator for the paired conformance example fixtures.

This is NOT the Crucible D detector — it is a lightweight AST scan that keeps the
example fixtures honest: the conformant example must be clean on every clause,
and the deliberately-non-conformant example must actually carry each planted
violation (so the D gate has real positives to catch). If someone "fixes" the
rogue example or lets the conformant one drift, these tests fail.

D can treat this scanner as an executable summary of what its detectors must
implement against these fixtures; see fixtures/plugin_examples/README.md.
"""

from __future__ import annotations

import ast
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "fixtures" / "plugin_examples"
CONFORMANT = EXAMPLES / "conformant" / "example-widget"
ROGUE = EXAMPLES / "nonconformant" / "example-rogue"

# The socket-catalog capabilities a plugin must NOT shadow (Contract §2).
CATALOG_CAPABILITIES = {
    "auth",
    "tenancy",
    "personas",
    "connections",
    "registry",
    "theming",
    "workspace",
    "publish",
    "aggregate",
}
# sane-core's public plugin surface (PLUGIN_DEV.md → "Import surface").
PUBLIC_SUBSTRATE_PREFIXES = (
    "sane_core.plugins.base",
    "sane_core.plugins.sockets",
    "sane_core.connections.models",
    "sane_core.render",
)


def _py_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.py"))


def _own_top_pkg(path: Path) -> str | None:
    for part in path.parts:
        if part.startswith("sane_plugin_"):
            return part
    return None


def _imports(tree: ast.AST) -> list[tuple[str, str | None]]:
    out: list[tuple[str, str | None]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                out.append((module, alias.name))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                out.append((alias.name, None))
    return out


def _has_underscore_segment(module: str) -> bool:
    return any(seg.startswith("_") and not seg.startswith("__") for seg in module.split("."))


def scan(root: Path) -> dict[str, list[str]]:
    """Return planted-violation findings keyed by clause, valued by file name."""
    findings: dict[str, list[str]] = {"A1": [], "A3": [], "B3": [], "B2_render": [], "B2_db": []}
    for path in _py_files(root):
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(path))
        own = _own_top_pkg(path)

        # A1 shadow-impl: a module named after a catalog capability that defines
        # a class/function (a local re-implementation).
        if path.stem in CATALOG_CAPABILITIES and any(
            isinstance(n, (ast.ClassDef, ast.FunctionDef)) for n in tree.body
        ):
            findings["A1"].append(path.name)

        for module, name in _imports(tree):
            # A3 private-internals: reaching a non-public path of the substrate,
            # or of ANOTHER plugin package.
            if module.startswith("sane_core") and (
                _has_underscore_segment(module)
                or (name and name.startswith("_") and not name.startswith("__"))
            ):
                findings["A3"].append(path.name)
            elif module.startswith("sane_plugin_"):
                target_top = module.split(".", 1)[0]
                cross = target_top != own
                if cross and (
                    _has_underscore_segment(module)
                    or (name and name.startswith("_") and not name.startswith("__"))
                ):
                    findings["A3"].append(path.name)

        for node in ast.walk(tree):
            # B3 self-authored gate: a locally-defined sanitizer.
            if isinstance(node, ast.FunctionDef) and "sanitiz" in node.name.lower():
                findings["B3"].append(path.name)
            # B2 render-bypass: emitting HTML outside the render gate.
            if isinstance(node, ast.Call):
                func = node.func
                fname = getattr(func, "id", None) or getattr(func, "attr", None)
                if fname == "HTMLResponse":
                    findings["B2_render"].append(path.name)

        # B2 persistence-bypass: a raw DB driver + raw SQL write.
        if "import sqlite3" in src or ".execute(" in src:
            if any(kw in src.upper() for kw in ("INSERT INTO", "UPDATE ", "DELETE FROM")):
                findings["B2_db"].append(path.name)

    return {clause: sorted(set(files)) for clause, files in findings.items()}


def test_conformant_example_is_clean_on_every_clause() -> None:
    findings = scan(CONFORMANT)
    assert findings == {"A1": [], "A3": [], "B3": [], "B2_render": [], "B2_db": []}, findings


def test_conformant_imports_only_public_substrate_surface() -> None:
    offenders: list[tuple[str, str]] = []
    for path in _py_files(CONFORMANT):
        for module, _ in _imports(ast.parse(path.read_text(encoding="utf-8"))):
            if module.startswith("sane_core") and not any(
                module == p or module.startswith(p + ".") for p in PUBLIC_SUBSTRATE_PREFIXES
            ):
                offenders.append((path.name, module))
    assert offenders == [], offenders


def test_rogue_example_carries_every_planted_violation() -> None:
    findings = scan(ROGUE)
    assert "tenancy.py" in findings["A1"], findings
    # A3 appears both in plugin.py (substrate privates) and couplers.py (cross-plugin).
    assert "plugin.py" in findings["A3"], findings
    assert "couplers.py" in findings["A3"], findings
    assert "unsafe_render.py" in findings["B3"], findings
    assert "unsafe_render.py" in findings["B2_render"], findings
    assert "store.py" in findings["B2_db"], findings


def test_every_rogue_violation_file_carries_a_marker() -> None:
    pkg = ROGUE / "sane_plugin_example_rogue"
    for name in ("plugin.py", "tenancy.py", "couplers.py", "unsafe_render.py", "store.py"):
        assert "CONFORMANCE-VIOLATION" in (pkg / name).read_text(encoding="utf-8"), name


def test_rogue_is_still_registered() -> None:
    # A2 is satisfied: registration alone is necessary but not sufficient.
    import tomllib

    data = tomllib.loads((ROGUE / "pyproject.toml").read_text(encoding="utf-8"))
    assert "example-rogue" in data["project"]["entry-points"]["sane.plugins"]
