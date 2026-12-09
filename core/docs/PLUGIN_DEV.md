# Plugin Development

> **Status: current as of sane-core 0.5.0** (Extraction Wave 1, spec 003).
> The plugin host + socket registry shipped in 0.4.0 (ADR_S0013 / S0003 /
> S0004); 0.5.0 shipped the first real out-of-tree packages. The worked
> example below IS those packages — copy it. Canonical catalog:
> [Tortu-Sane/sane-plugins](https://github.com/Tortu-Sane/sane-plugins).
> Socket contracts: `specs/002-socket-registry-plugin-loader/contracts/socket-protocols.md`.

---

## What a plugin is

A Sane plugin is an **ordinary pip distribution** that declares one entry
point in the `sane.plugins` group, resolving to a `BasePlugin` subclass. The
host discovers it via `importlib.metadata`, gates it by the consuming app's
`[tool.sane.plugins]` pin table (*installed ≠ active*), binds its `fulfills`
entries to named sockets, and isolates its failures.

Naming contract (ADR_S0005 §3, research R1 — one identifier everywhere):

| Thing | Value |
|---|---|
| Monorepo directory | `plugins/<id>/` in tortu-community/sane (e.g. `plugins/publish/`) |
| pip distribution | `sane-plugin-<id>` (e.g. `sane-plugin-publish`) |
| Import package | `sane_plugin_<id>` (flat layout, hatchling) |
| Entry-point name = plugin id | `<id>` (e.g. `publish`) |

## pyproject anatomy (the real thing)

`plugins/publish/pyproject.toml`:

```toml
[project]
name = "sane-plugin-publish"
version = "0.1.0"
requires-python = ">=3.11,<3.13"
license = "Apache-2.0"
dependencies = ["sane-core>=0.5.0,<0.6"]

[project.entry-points."sane.plugins"]
publish = "sane_plugin_publish.plugin:PublishPlugin"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["sane_plugin_publish"]
```

The `<0.6` cap is deliberate: pre-1.0, sane-core minors may break (ADR_S0001);
each sane-core minor bump is a deliberate plugin re-release.

**Import surface.** Plugins import only sane-core's public plugin surface:
`sane_core.plugins.base` (`BasePlugin`, `TargetDescriptor`, `Modality`, `Maturity`),
`sane_core.plugins.sockets.base` (`SocketBinding`), `sane_core.plugins.sockets.{publish,aggregate}`
(specs + payload shapes), `sane_core.plugins.sockets.testing` (`assert_fulfills`,
tests only), and `sane_core.connections.models.ConnectionType`. No substrate
reach-ins.

## The plugin class

```python
# sane_plugin_publish/plugin.py (abridged)
from typing import ClassVar

from sane_core.connections.models import ConnectionType
from sane_core.plugins.base import BasePlugin, Maturity, Modality, TargetDescriptor
from sane_core.plugins.sockets.base import SocketBinding

from sane_plugin_publish.adapters.ghost import GhostAdapter


class PublishPlugin(BasePlugin):
    id: ClassVar[str] = "publish"
    name: ClassVar[str] = "Publish Targets"
    version: ClassVar[str] = "0.1.0"

    targets: ClassVar[list[TargetDescriptor]] = [
        TargetDescriptor(
            id="ghost",
            label="Ghost",
            modality=Modality.CLOUD,
            maturity=Maturity.REAL,
            value_prop="Publish to your self-hosted or Ghost(Pro) blog via the Admin API.",
            connection_types=[ConnectionType.PLATFORM_GHOST],
        ),
        # ...
    ]

    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/publish", socket_version="1.0.0",
            impl=GhostAdapter, target_id="ghost",
        ),
        # ...
    ]

    async def initialize(self) -> None:
        """No per-request setup — fulfillers are built per-dispatch."""
```

An `impl` is any class satisfying the socket's Protocol; the default binding
factory builds `impl(credentials, http_client=...)` from the dispatch-time
`FulfillerContext`. One plugin may depend on another as an ordinary pip
dependency — `sane-plugin-aggregate` imports its adapter classes from
`sane-plugin-publish` and only contributes `core/aggregate` bindings.

## Consuming a plugin (app operator)

Two steps, both required (ADR_S0013 §1):

```toml
# app pyproject.toml
[tool.sane.plugins]
"sane-plugin-publish" = "0.1.0"        # exact version…
# …or the pre-PyPI git+tag pin form (accepted verbatim by the pin gate):
# "sane-plugin-publish" = "git+https://github.com/Tortu-Sane/sane-plugins@publish-v0.1.0#subdirectory=core/publish"
```

```bash
uv add sane-plugin-publish==0.1.0      # install the distribution
```

Installed-but-unpinned → visibly `skipped`. Pinned-but-uninstalled → hard
`plugin.missing` startup failure.

## Dev loop against a substrate checkout

The sane-plugins monorepo is a uv workspace whose root `[tool.uv.sources]`
resolves `sane-core` editable from the sibling checkout:

```bash
cd sane-plugins
uv sync                                          # all members + editable sane-core
uv run --package sane-plugin-publish pytest core/publish/tests
./scripts/test.sh                                # every member, ≥80% coverage each
uv build --package sane-plugin-publish           # wheel for the smoke test
```

Mirror image on the substrate side: sane-core's own dev environment installs
the packages back (dependency-group `plugins`, path-editable `[tool.uv.sources]`,
real pins — `backend/pyproject.toml`), so its suite exercises the packaged
fulfillers. Sync with default groups or startup fails on the pins.

## Testing your plugin (`assert_fulfills`)

sane-core ships the conformance helper so plugin repos don't invent one
(ADR_S0003 §3). It checks Protocol presence AND signatures (parameter names,
kinds, async-ness) — drift `runtime_checkable` cannot see:

```python
import pytest
from sane_core.plugins.sockets.publish import PUBLISH
from sane_core.plugins.sockets.aggregate import AGGREGATE
from sane_core.plugins.sockets.testing import assert_fulfills
from sane_plugin_publish.adapters import GhostAdapter, MediumAdapter, SubstackAdapter


@pytest.mark.parametrize("adapter_cls", [GhostAdapter, SubstackAdapter, MediumAdapter])
def test_fulfills_both_sockets(adapter_cls: type) -> None:
    assert_fulfills(adapter_cls, PUBLISH)
    assert_fulfills(adapter_cls, AGGREGATE)
```

Suite shape every wave copies (see `core/publish/tests/`): behavior tests
(`httpx.MockTransport`, plain pytest + pytest-asyncio, config copied from
sane-core's `[tool.pytest.ini_options]`), the conformance matrix, and
manifest-shape tests (instantiate the plugin class directly — no running app).
Loader integration is tested once, in sane-core's suite, via the real
installed packages; plugin suites do not re-test the host.

## Switching plugins on and off

An app turns a plugin on by pinning it. After that, a super admin can switch
it off and on again at `/admin/plugins` (`GET /api/v1/admin/plugins`,
`PUT /api/v1/admin/plugins/{id}` with `{"on": false}`), with no redeploy.
The switches live in `sane.plugin_switches` (`sane_core.plugins.switches`).

| | Switched off | Switched back on |
|---|---|---|
| Routes | 404 `plugin_off` at once, before any plugin code runs | answer again at once, if the code is loaded |
| Background tasks | skipped when they come up | run again |
| Screens | `GET /api/v1/plugins` reports `status.switched_off` and an empty `nav` | nav back |
| Code and its dependencies | stay loaded until the next restart; after it, not imported | loaded at the next restart if they weren't |
| Data | kept; deleting it is a separate step that asks first | as it was |

`restart_required` on each row of `GET /api/v1/admin/plugins` says when the
switch and the loaded code disagree. With `ADMIN_RESTART_ENABLED=true`,
`POST /api/v1/admin/restart` ends the server process gracefully so its
restart policy (Docker's `restart: unless-stopped`) brings it back; without a
restart policy the app would stay down, so it is off by default. It restarts
the web process; the job worker keeps skipping the plugin's tasks until the
next deploy restarts it.

What a plugin needs to do: nothing. Keep optional dependencies in the
plugin's own distribution (or an extra) so they are only imported with it, and
keep shared code in a package the app imports itself, so switching a plugin
off never takes shared code with it.

Only plugins from outside sane-core can be switched. sane-core's built-ins
(sign-in among them) are shared code and stay on; `SANE_PLUGINS_DISABLED`
still turns them off from the deploy. A plugin the deploy turned off or didn't
pin can't be switched on from settings.

Each process keeps its copy of the switches for `PLUGIN_SWITCH_REFRESH_SECONDS`
(default 5), so a change reaches every web worker and the job worker within
that time.

## Credentials

Plugins never store credentials. The substrate decrypts the Connection
(Fernet) and hands the fulfiller a `FulfillerContext(credentials=...,
http_client=..., target_id=...)` at dispatch time; error summaries surfaced
through the host are secret-free.

## Releases

Per-plugin SemVer, per-plugin CHANGELOG, per-plugin git tags in the monorepo:
`<id>-vX.Y.Z` (e.g. `publish-v0.1.0`) — the ref the pre-PyPI `git+…@tag` pins
reference.
