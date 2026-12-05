A Sane admin can switch a plugin off and on again at `/admin/plugins`, with
no redeploy. Off stops the plugin's routes (404 `plugin_off`), background
tasks and nav at once and keeps its data. Its code stays loaded until the
server restarts; after a restart the loader doesn't import it at all. The
switches live in the new `sane.plugin_switches` table (run `db upgrade`), a
change reaches every process within `PLUGIN_SWITCH_REFRESH_SECONDS`, and
`ADMIN_RESTART_ENABLED=true` adds a Restart button for installs whose process
manager restarts the server (Docker's `restart: unless-stopped`). sane-core's
built-ins, sign-in among them, can't be switched.
