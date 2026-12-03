**Demo mode** (`sane_core.demo`, `DEMO`, off by default): a demo site runs the
app's own code with fake data that resets itself. With `DEMO` on, every page
shows a "Demo: data resets every N hours" banner (`demo` on
`GET /api/v1/auth/providers`), the login page offers a one-click "Try the demo"
sign-in (`POST /api/v1/auth/demo`, not mounted otherwise), and the job worker
wipes and reseeds only the demo data on `DEMO_RESET_CRON` (default every 6
hours); with `ENV=production` the reset also needs
`DEMO_ALLOW_PRODUCTION_RESET`. The seed makes `@example.com` demo users, a demo
group and sample posts with polyfactory and a fixed seed; apps add rows with
`register_demo_seeder` and plugins with `BasePlugin.demo_seeder()`. New
`demo_marks` table; `python -m sane_core.cli demo seed|reset`. See
`docs/DEMO.md`.
