# oauth-connect

> **Status**: sign-in (Google, Microsoft, magic link) and connecting Google
> accounts shipped.

## What this plugin is

One plugin for every way in and every outside account, on
[Authlib](https://authlib.org/):

- **Sign-in**: Google and Microsoft (OpenID Connect) and magic link. Password
  sign-in stays in sane-core (`sane_core/auth/`).
- **Outside accounts**: provider settings, connect and callback routes, and
  tokens stored through sane-core's Connections store. Google today, the one
  OAuth credential type the store has (`google-oauth`).

**Socket**: none. **On by default**: yes, every app needs sign-in.

## Where the code lives, and why

The code ships inside the sane-core distribution as a built-in plugin, at
[`core/backend/sane_core/plugins/builtin/oauth_connect/`](../../core/backend/sane_core/plugins/builtin/oauth_connect/),
registered through sane-core's `sane.plugins` entry points like
`design-agent`. It is not a separate package in this folder, because under the
plugin host's contract a separate package can't be on by default:

- The host loads a non-core distribution only when the app pins it in
  `[tool.sane.plugins]`, so every app would have to add a dependency and a pin
  before anyone could sign in.
- The plugin uses sane-core's users, sessions and settings, so sane-core
  depending on it to install it by default would be a dependency cycle.

As a built-in it loads with no pin, rides the same discovery path, mounts its
routes inside the host's route error boundary, and shows on
`GET /api/v1/plugins`. `SANE_PLUGINS_DISABLED=oauth-connect` turns it off and
leaves password sign-in only. If the plugin host later gets a way to ship a
default-on external package, the module can move here unchanged.

## Routes

The host mounts the plugin at `/api/v1/auth` (`api_prefix = "/auth"`), so the
sign-in URLs are the ones sane-core always served:

| Route | What |
|---|---|
| `GET /api/v1/auth/oauth/{provider}/authorize` | Start Google or Microsoft sign-in |
| `GET /api/v1/auth/oauth/{provider}/callback` | Provider redirect target |
| `POST /api/v1/auth/magic-link/request` | Email a sign-in link (always 202) |
| `POST /api/v1/auth/magic-link/verify` | Use a link and open a session |
| `GET /api/v1/auth/connect/providers` | Providers this install can connect (signed in) |
| `GET /api/v1/auth/connect/{provider}/start` | Start connecting an outside account (signed in) |
| `GET /api/v1/auth/connect/{provider}/callback` | Store the tokens, return to the app |

`GET /api/v1/auth/providers` stays in core and asks this plugin which of its
methods are on.

### Connecting an account

`start` takes an optional `name` (the connection's label, default the
provider's name; connecting again under the same name replaces its tokens)
and `next` (an app path to land on, default `/connections`). The callback
lands there with `connected=<provider>&connection_id=<id>` or
`connect_error=invalid|cancelled|exchange_failed|no_refresh_token`. Google is
asked for offline access with `prompt=consent`, so a refresh token comes back
every time; it is stored with the client that minted it, as the store's
`google-oauth` shape expects. The flow only completes for the signed-in user
who started it. Code that calls Google for the owner gets a short-lived
access token from `sane_core.connections.google.google_access_token`, which
refreshes and caches it (see `core/docs/DATA_MODEL.md`, Connections).

## Security

- **State and PKCE** on every OAuth flow: Authlib makes the state and the
  S256 verifier; both ride a Fernet-sealed, httpOnly cookie with a 10-minute
  TTL, and the code exchange goes through Authlib's client.
- **Exact redirect URIs from configuration**: `APP_BASE_URL` (else the first
  `ALLOWED_ORIGINS` entry) plus the route path. The request's Host header is
  never used.
- **No open redirects**: the post-sign-in target is read only from the sealed
  cookie and must be an app-relative path.
- ID tokens: signature checked by joserfc against the provider's JWKS, claims
  by Authlib's `CodeIDToken` (issuer, audience, expiry). Account linking and
  pre-account-takeover rules are unchanged.

## Settings

All keys are in [`core/.env.example`](../../core/.env.example): `APP_BASE_URL`,
`AUTH_GOOGLE_*`, `AUTH_MICROSOFT_*`, `AUTH_MAGIC_LINK_ENABLED`,
`MAGIC_LINK_*`, `RESEND_API_KEY`, `EMAIL_FROM`, `OAUTH_CONNECT_GOOGLE_*`.

## Not yet

- Microsoft, GitHub and generic OAuth/OIDC accounts: each needs its own
  credential type in the Connections store first.
- Revoking at the provider when a connection is deleted.
- A "Connect Google" button on the Connections page.
