**Background jobs and a scheduler** (`sane_core.jobs`, on procrastinate with
psycopg 3): core, apps (`register_jobs`, `JOBS_MODULES`) and plugins
(`BasePlugin.job_blueprint()`) register tasks and cron periodic tasks; a new
migration creates procrastinate's tables in their own `procrastinate` schema;
`python -m sane_core.cli jobs worker` runs them, as the `worker` service in
both compose files. The maps plugin can refresh its feeds on a timer
(`MAPS_FEED_REFRESH_CRON`, off by default). See `docs/JOBS.md`.
