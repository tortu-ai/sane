Code can now get an access token for a connected Google account:
`sane_core.connections.google.google_access_token(db, connection=...)` runs
the refresh grant with the stored refresh token, caches the access token in
memory until a minute before it expires, and keeps the connection's health
up to date (`ok`, `failed` when Google refuses the refresh token and the
account must be connected again, `degraded` when Google can't be reached).
The Connections page's Test button now checks a Google connection the same
way instead of only decrypting it.
