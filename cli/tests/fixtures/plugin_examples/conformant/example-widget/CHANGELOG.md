# Changelog — sane-plugin-example-widget

All notable changes to this plugin are documented here. Per-plugin SemVer,
per-plugin git tags in the monorepo (`example-widget-vX.Y.Z`).

## [0.1.0] — 2026-07-03T12:00:00+00:00

### Added

- Scaffolded by `sane new-plugin` against sane-core 1.0.0.
- Registered `sane.plugins` entry point `example-widget` →
  `sane_plugin_example_widget.plugin:ExampleWidgetPlugin`.
- Stub `core/publish` fulfiller (`ExampleWidgetAdapter`) with a green
  `assert_fulfills` conformance test. Replace it with your capability.
