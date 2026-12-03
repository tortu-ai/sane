"""Auto-carry-over: discover a migrated app's OWN routers and re-mount them
under the sane-core substrate shim (sane boot P1, Fable ruling ①).

Motivation
----------
A migrate path that boots a bare ``create_sane_app`` shim and leaves every app's
routers hand-wired is not a *finished* tool. Fable ruling ① makes route
carry-over a tool gap to close now: the migrate path auto-mounts the migrated
app's routers as ``extra_routers`` and *surfaces* (never silently shadows) any
collision with a sane-native route.

The generalizable convention (side-effect-safe)
-----------------------------------------------
sane boot preserves the app's prior entry point verbatim as ``main_legacy.py``.
A well-formed FastAPI app imports its routers from their OWN source modules and
mounts them via ``app.include_router(<target>, ...)``. Carry-over is a *static*
``ast`` read of ``main_legacy.py``:

1. identify the ``FastAPI(...)`` instance(s) and every ``<app>.include_router``
   call performed on them (conservative — if the app instance can't be
   identified, nothing is harvested; see below);
2. for each carried router, resolve its target expression's ROOT name back to
   the ``import``/``from-import`` in ``main_legacy.py`` that bound it, and
   **re-emit that same import statement** in the shim — importing the router's
   own source module, NOT ``main_legacy`` (importing ``main_legacy`` would run
   the legacy app's module-level side effects: a second ``FastAPI()``, DB
   connects, env reads → double-init / boot failure);
3. replay the include onto an aggregator ``APIRouter`` using the same target
   expression and **all** of the original include kwargs, handed to
   ``create_sane_app(extra_routers=[_carry])``.

Because the shim lives at the exact path the legacy entry point did
(e.g. ``backend/<package>/main.py``), the legacy's own import statements
(including relative ones) resolve identically from the shim.

Fail-safe, never paper over
---------------------------
A router is carried ONLY when its root name is bound by a module-level import
(side-effect-free source), the app instance is statically identified, and every
include kwarg is a safe literal. Anything else — a router defined inline in
``main_legacy`` (assignment/factory), a dynamic target, an unidentified app, or a
non-literal kwarg such as ``dependencies=[Depends(...)]`` or
``prefix=settings.API_V1_STR`` — is recorded as :class:`UncarriedTarget` (with a
reason) and surfaced for the parity gate. It is never dropped silently and the
app is never imported to reach it.

Factory loops
-------------
A ``for <var> in <factory()>: app.include_router(<var>, prefix="...", ...)`` loop
is carried by REPLAYING the loop in the shim — importing the factory from its
source module and re-running it to mount every router it produces — but only when
the factory is a call whose root name resolves to an importable source, the
include prefix is a non-empty literal (so collision detection still works), and
every kwarg is replayable. Otherwise the include stays ``uncarried``.

Conflict detection
------------------
The substrate mounts under the reserved prefixes in
:data:`SANE_NATIVE_PREFIXES`. A carried include whose literal prefix lands under
one is recorded as a :class:`RouteCollision` (surfaced, not resolved —
``create_sane_app`` mounts ``extra_routers`` last, latest-wins is intentional).
A carried router with NO literal include-site prefix may still collide via a
prefix set on the ``APIRouter`` itself in its source module (not inspected here);
those are recorded in ``collision_unverifiable`` so the gate adjudicates them.
App-level middleware (``app.add_middleware(...)``) is recorded too — legacy
auth/rate-limit middleware must be surfaced, not silently lost.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

# Substrate-reserved mount prefixes (sane_core.main.create_sane_app + FastAPI
# docs surfaces). A carried route landing under one collides with sane-native.
SANE_NATIVE_PREFIXES: tuple[str, ...] = (
    "/api/v1",
    "/.well-known",
    "/docs",
    "/redoc",
    "/openapi.json",
)

_HTTP_METHODS = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace", "api_route"}
)


@dataclass
class CarriedRouter:
    """One ``include_router`` the shim replays onto the aggregator.

    When ``loop_over`` is set, this is a FACTORY carry: the shim replays a loop
    ``for <ref> in <loop_over>: _carry.include_router(<ref>, <kwargs>)`` — carrying
    every router the factory produces at runtime, under the literal prefix.
    """

    ref: str  # verbatim target expression (or the loop variable, for factory carries)
    imports: list[str] = field(default_factory=list)  # source-module import lines
    include_kwargs: list[str] = field(default_factory=list)  # verbatim "name=value"
    prefix: str | None = None  # literal include-site prefix, or None if absent
    loop_over: str | None = None  # factory call expr to iterate (factory carry)

    @property
    def label(self) -> str:
        """Human/manifest label — shows the factory loop for factory carries."""
        if self.loop_over is not None:
            return f"for {self.ref} in {self.loop_over}"
        return self.ref


@dataclass
class UncarriedTarget:
    """An include target that could not be safely carried — surfaced, not dropped."""

    ref: str
    reason: str


@dataclass
class RouteCollision:
    """A carried route path that overlaps a reserved sane-native prefix."""

    path: str
    source: str


@dataclass
class AppMiddleware:
    """An ``app.add_middleware(...)`` on the legacy app — surfaced for the gate."""

    ref: str  # unparsed first argument (the middleware class), or "<dynamic>"
    detail: str  # the full unparsed call


@dataclass
class CarryoverPlan:
    """Result of discovering an app's routers from ``main_legacy.py``."""

    routers: list[CarriedRouter] = field(default_factory=list)
    collisions: list[RouteCollision] = field(default_factory=list)
    uncarried: list[UncarriedTarget] = field(default_factory=list)
    direct_app_routes: list[str] = field(default_factory=list)
    app_middleware: list[AppMiddleware] = field(default_factory=list)
    collision_unverifiable: list[str] = field(default_factory=list)
    app_identified: bool = True

    @property
    def has_routers(self) -> bool:
        return bool(self.routers)


def _import_bindings(tree: ast.Module) -> dict[str, str]:
    """Map each module-level-imported local name → the import line that binds it.

    Only imports are recorded — a name bound by assignment/def is NOT here, so a
    router defined inline in ``main_legacy`` is (correctly) not resolvable to a
    side-effect-free source import.
    """
    bindings: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            mod = ("." * node.level) + (node.module or "")
            for alias in node.names:
                if alias.name == "*":
                    continue
                if alias.asname:
                    bindings[alias.asname] = f"from {mod} import {alias.name} as {alias.asname}"
                else:
                    bindings[alias.name] = f"from {mod} import {alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bindings[alias.asname] = f"import {alias.name} as {alias.asname}"
                else:
                    # ``import a.b.c`` binds ``a``; the full dotted path is importable.
                    bindings[alias.name.split(".")[0]] = f"import {alias.name}"
    return bindings


def _fastapi_app_names(tree: ast.Module) -> set[str]:
    """Names assigned a literal ``FastAPI(...)`` instance at module scope.

    Handles both plain (``app = FastAPI()``) and annotated
    (``app: FastAPI = FastAPI()``) assignments. Deliberately narrow (#9): a
    factory/aliased app (``app = create_app()``) is NOT matched, so we do not
    mis-harvest composed ``parent.include_router(child)`` calls — we flag
    conservatively instead of guessing.
    """
    apps: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            fname = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if fname == "FastAPI":
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        apps.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.Call):
            func = node.value.func
            fname = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if fname == "FastAPI" and isinstance(node.target, ast.Name):
                apps.add(node.target.id)
    return apps


def _const_str(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _root_name(node: ast.expr) -> str | None:
    """Root ``Name`` of a ``Name``/``Attribute`` chain (``jobs.router`` -> ``jobs``)."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _is_safe_literal(node: ast.expr) -> bool:
    """Whether *node* is a pure literal safe to replay verbatim in the shim.

    Constants and (possibly nested) list/tuple/set/dict of constants qualify;
    anything referencing a name/call/attribute (e.g. ``Depends(...)``,
    ``settings.API_V1_STR``) does not — replaying it would need imports we won't
    chase, so the router is flagged for review instead.
    """
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_safe_literal(e) for e in node.elts)
    if isinstance(node, ast.Dict):
        return all(
            k is not None and _is_safe_literal(k) and _is_safe_literal(v)
            for k, v in zip(node.keys, node.values, strict=False)
        )
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return _is_safe_literal(node.operand)
    return False


def _replay_kwargs(keywords: list[ast.keyword]) -> tuple[bool, list[str], str | None, str]:
    """Replay ALL include kwargs, or reject the router.

    Returns ``(ok, rendered_kwargs, literal_prefix, reason)``. ``ok`` is False
    (with a reason) when any kwarg is a ``**splat`` or a non-literal value —
    dropping a kwarg silently (e.g. ``dependencies=``) would un-guard a route, so
    the whole router is flagged for review instead.
    """
    rendered: list[str] = []
    literal_prefix: str | None = None
    for kw in keywords:
        if kw.arg is None:
            return False, [], None, "router mounted with a **kwargs splat (non-replayable)"
        if not _is_safe_literal(kw.value):
            return False, [], None, f"non-literal include_router kwarg '{kw.arg}'"
        rendered.append(f"{kw.arg}={ast.unparse(kw.value)}")
        if kw.arg == "prefix":
            literal_prefix = _const_str(kw.value)
    return True, rendered, literal_prefix, ""


def _collides(path: str) -> bool:
    p = path if path.startswith("/") else "/" + path
    return any(p == pre or p.startswith(pre + "/") for pre in SANE_NATIVE_PREFIXES)


def _inline_route_paths(tree: ast.Module, target_name: str) -> list[str]:
    """Route path literals declared on *target_name* via decorators in this module."""
    paths: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            func = dec.func
            if not isinstance(func, ast.Attribute) or func.attr not in _HTTP_METHODS:
                continue
            if _root_name(func.value) != target_name:
                continue
            if dec.args:
                # A non-literal path (e.g. @app.get(SOME_CONST)) is still a real
                # route — surface its existence rather than dropping it silently.
                lit = _const_str(dec.args[0])
                if lit is not None:
                    paths.append(lit)
                else:
                    paths.append(f"<non-literal:{ast.unparse(dec.args[0])}>")
            else:
                paths.append("<non-literal>")
    return paths


def _app_middleware(tree: ast.Module, app_names: set[str]) -> list[AppMiddleware]:
    """Every ``<app>.add_middleware(...)`` call on the legacy app (#3)."""
    out: list[AppMiddleware] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr != "add_middleware":
            continue
        if app_names and _root_name(func.value) not in app_names:
            continue
        ref = ast.unparse(node.args[0]) if node.args else "<dynamic>"
        out.append(AppMiddleware(ref=ref, detail=ast.unparse(node)))
    return out


def _try_factory_loop(
    for_node: ast.For,
    plan: CarryoverPlan,
    bindings: dict[str, str],
    app_names: set[str],
    handled: set[int],
) -> None:
    """Carry a factory-produced router loop, or surface it as uncarried.

    Handles the shape ``for <var> in <factory()>: app.include_router(<var>, ...)``.
    It carries ONLY when the factory is a call whose root name resolves to an
    importable source module AND the include prefix is a non-empty literal AND
    every kwarg is replayable. Otherwise the include is surfaced as ``uncarried``
    (fail-safe — never guess). Every include it touches is marked ``handled`` so
    the main pass does not double-process it.
    """
    if not isinstance(for_node.target, ast.Name):
        return
    loopvar = for_node.target.id

    for node in ast.walk(for_node):
        if node is for_node or not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr != "include_router":
            continue
        if _root_name(func.value) not in app_names:
            continue
        if not node.args or _root_name(node.args[0]) != loopvar:
            continue

        # This include mounts the loop variable — it is a factory-loop include.
        handled.add(id(node))
        iter_ = for_node.iter
        iter_expr = ast.unparse(iter_)

        if not isinstance(iter_, ast.Call):
            plan.uncarried.append(
                UncarriedTarget(
                    f"for {loopvar} in {iter_expr}",
                    "router loop does not iterate an importable factory call",
                )
            )
            continue
        factory_root = _root_name(iter_.func)
        if factory_root is None or factory_root not in bindings:
            plan.uncarried.append(
                UncarriedTarget(iter_expr, "router factory not resolvable to an importable source")
            )
            continue

        ok, rendered_kwargs, literal_prefix, reason = _replay_kwargs(node.keywords)
        if not ok:
            plan.uncarried.append(UncarriedTarget(iter_expr, reason))
            continue
        if not literal_prefix:
            plan.uncarried.append(
                UncarriedTarget(iter_expr, "factory router has no literal include prefix")
            )
            continue

        plan.routers.append(
            CarriedRouter(
                ref=loopvar,
                imports=[bindings[factory_root]],
                include_kwargs=rendered_kwargs,
                prefix=literal_prefix,
                loop_over=iter_expr,
            )
        )
        if _collides(literal_prefix):
            plan.collisions.append(RouteCollision(path=literal_prefix, source=iter_expr))


def discover(legacy_main_source: str) -> CarryoverPlan:
    """Discover carry-over routers + collisions + surfaced gaps from a legacy main.

    Total: a syntactically-broken legacy main yields an empty plan rather than
    raising, so migration still completes and "nothing auto-carried" is explicit.
    """
    plan = CarryoverPlan()
    try:
        tree = ast.parse(legacy_main_source)
    except SyntaxError:
        return plan

    bindings = _import_bindings(tree)
    app_names = _fastapi_app_names(tree)
    plan.app_identified = bool(app_names)
    plan.app_middleware = _app_middleware(tree, app_names)

    # Factory-loop carries run first — they mark their include calls `handled`
    # so the main include pass below skips them (no double-processing).
    handled: set[int] = set()
    if plan.app_identified:
        for node in ast.walk(tree):
            if isinstance(node, ast.For):
                _try_factory_loop(node, plan, bindings, app_names, handled)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if id(node) in handled:
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr != "include_router":
            continue

        target = node.args[0] if node.args else None
        expr = ast.unparse(target) if target is not None else "<none>"

        # #9 — if the app instance can't be identified, do not harvest; flag.
        if not plan.app_identified:
            plan.uncarried.append(
                UncarriedTarget(expr, "FastAPI app instance not statically identified")
            )
            continue
        # Only includes performed on a discovered FastAPI() app — composed
        # `parent.include_router(child)` on non-app receivers is left alone
        # (it rides in when the parent's source module is imported).
        if _root_name(func.value) not in app_names:
            continue
        if target is None:
            plan.uncarried.append(UncarriedTarget(expr, "include_router called with no router"))
            continue

        root = _root_name(target)
        if root is None:
            plan.uncarried.append(
                UncarriedTarget(expr, "router target is a dynamic expression (not a name)")
            )
            continue
        if root not in bindings:
            plan.uncarried.append(
                UncarriedTarget(expr, "router not resolvable to a side-effect-free source import")
            )
            continue

        ok, rendered_kwargs, literal_prefix, reason = _replay_kwargs(node.keywords)
        if not ok:
            plan.uncarried.append(UncarriedTarget(expr, reason))
            continue

        plan.routers.append(
            CarriedRouter(
                ref=expr,
                imports=[bindings[root]],
                include_kwargs=rendered_kwargs,
                prefix=literal_prefix,
            )
        )
        if literal_prefix:
            if _collides(literal_prefix):
                plan.collisions.append(RouteCollision(path=literal_prefix, source=expr))
        else:
            # No usable include-site prefix — absent OR an explicit "" (which is
            # path-equivalent to no prefix). A prefix on the APIRouter itself (its
            # source module, not inspected) could still collide (#10).
            plan.collision_unverifiable.append(expr)

    # Routes hung directly on the app (@app.get) can't ride extra_routers — flag.
    for app_name in app_names:
        plan.direct_app_routes.extend(_inline_route_paths(tree, app_name))

    return plan


def render_carryover_block(plan: CarryoverPlan) -> str:
    """Render the shim's auto-carry-over section (imports + aggregator).

    Imports the routers' OWN source modules (never ``main_legacy``). Returns ""
    when nothing was carried, leaving a plain bare-boot shim.
    """
    if not plan.has_routers:
        return ""
    import_lines: list[str] = []
    seen: set[str] = set()
    for router in plan.routers:
        for line in router.imports:
            if line not in seen:
                seen.add(line)
                import_lines.append(line)

    lines = ["from fastapi import APIRouter", ""]
    lines.extend(import_lines)
    lines.extend(
        [
            "",
            "# --- Auto-carried application routers (sane boot P1 auto-carry-over) ---------",
            "# Imported from their OWN source modules (never main_legacy) and re-mounted with",
            "# their original include kwargs. Collisions are recorded in",
            "# docs/planning/migration-legacy.json for review.",
            "_carry = APIRouter()",
        ]
    )
    for router in plan.routers:
        if router.loop_over is not None:
            # Factory carry: replay the loop so every produced router mounts.
            lines.append(f"for {router.ref} in {router.loop_over}:")
            args = [router.ref, *router.include_kwargs]
            lines.append(f"    _carry.include_router({', '.join(args)})")
        else:
            args = [router.ref, *router.include_kwargs]
            lines.append(f"_carry.include_router({', '.join(args)})")
    return "\n".join(lines) + "\n"
