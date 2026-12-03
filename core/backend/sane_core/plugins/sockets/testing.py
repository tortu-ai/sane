"""Conformance helper for plugin authors — ``assert_fulfills``.

Runtime-checkable Protocols only verify *presence* of methods
(ADR_S0003 §3). This helper additionally compares signatures — parameter
names, kinds, and async-ness — so authors catch drift the host's
``issubclass`` check cannot see. Plugin authors run this in their own
suites against their pinned sane-core; sane-core runs it against every
builtin fulfiller.
"""

from __future__ import annotations

import inspect
from typing import Protocol

from sane_core.plugins.sockets.base import SocketSpec


def _protocol_methods(protocol: type) -> list[str]:
    """Public callable members declared by the Protocol (or its Protocol bases)."""
    names: set[str] = set()
    for klass in protocol.__mro__:
        if klass in (Protocol, object) or klass.__name__ in ("Protocol", "Generic"):
            continue
        for name, value in vars(klass).items():
            if name.startswith("_"):
                continue
            if callable(value):
                names.add(name)
    return sorted(names)


def assert_fulfills(impl: type, spec: SocketSpec) -> None:
    """Assert ``impl`` structurally satisfies ``spec.protocol``.

    1. ``issubclass(impl, spec.protocol)`` — presence (what the host checks
       at runtime).
    2. ``inspect.signature`` comparison per Protocol method — parameter
       names, kinds, and async-ness must match (what ``runtime_checkable``
       CANNOT see).

    Raises AssertionError with a precise diff on mismatch.
    """
    protocol = spec.protocol
    problems: list[str] = []

    try:
        presence_ok = issubclass(impl, protocol)
    except TypeError as exc:
        raise AssertionError(
            f"{impl!r} cannot be checked against socket {spec.name!r}: {exc}"
        ) from exc
    if not presence_ok:
        problems.append(
            f"{impl.__name__} fails issubclass against protocol {protocol.__name__} "
            f"(missing method(s): "
            f"{', '.join(m for m in _protocol_methods(protocol) if not hasattr(impl, m)) or '?'})"
        )

    for method_name in _protocol_methods(protocol):
        impl_fn = getattr(impl, method_name, None)
        if impl_fn is None:
            problems.append(f"{impl.__name__} is missing method {method_name!r}")
            continue
        proto_fn = getattr(protocol, method_name)

        proto_async = inspect.iscoroutinefunction(proto_fn)
        impl_async = inspect.iscoroutinefunction(impl_fn)
        if proto_async and not impl_async:
            problems.append(
                f"{impl.__name__}.{method_name} must be `async def` "
                f"(protocol {protocol.__name__}.{method_name} is a coroutine function)"
            )

        try:
            proto_sig = inspect.signature(proto_fn)
            impl_sig = inspect.signature(impl_fn)
        except (TypeError, ValueError) as exc:
            problems.append(f"{impl.__name__}.{method_name}: signature not inspectable ({exc})")
            continue

        proto_params = [(p.name, p.kind) for p in proto_sig.parameters.values()]
        impl_params = [(p.name, p.kind) for p in impl_sig.parameters.values()]
        if proto_params != impl_params:
            problems.append(
                f"{impl.__name__}.{method_name} signature mismatch:\n"
                f"  protocol: ({', '.join(n for n, _ in proto_params)})\n"
                f"  impl:     ({', '.join(n for n, _ in impl_params)})"
            )

    if problems:
        header = f"{impl.__name__} does not fulfill socket {spec.name!r} v{spec.version}:"
        raise AssertionError("\n".join([header, *[f"- {p}" for p in problems]]))
