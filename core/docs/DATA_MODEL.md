# Sane Data Model

> **Status: Normative for new tables.** This is the start of the data-model
> write-up. It sets the rules every table in sane-core and in apps built on
> Sane follows, then describes Sane's own tables as they change.

## Decisions (3 December 2026)

These were decided by the project owner on 3 December 2026. They narrow the
plan's "one data model for all nine apps": Sane's own tables are designed to
serve all nine apps, and each app's own tables are designed when that app's
tier comes.

1. **One database per app, with schemas inside it.** Each app's database
   holds Sane's tables in a `sane` Postgres schema and the app's own tables
   in a schema named after the app (`bugout`, `stax`). A plugin with tables
   (maps, costs) gets a schema of its own. Because they share one database,
   app tables link to Sane's users and groups with real foreign keys.
2. **Apps never change Sane's tables.** An app that needs more on a user or
   a group adds its own table keyed to that user or group.
3. **Separate migration histories.** Sane's migrations and each app's (and
   each plugin's) run as separate Alembic tracks, and an app declares the
   Sane version it needs.
4. **Postgres everywhere**, in development and tests too, through a local
   container. SQLite has no schemas, so it is not supported.
5. **UUIDv7 ids on every table.** They can't be guessed, they sort by time,
   and old app data imports without clashing.
6. **Every app row carries its group.** Group-owned rows have `tenant_id`
   (the group's id; a group is a `tenants` row), and one shared helper,
   `scope_to_tenant`, scopes every query by it so no screen can forget to.
   Postgres row-level security may be added later as a second lock.
7. **Each app has its own users.** There are no shared accounts across
   apps: the same person signs up to bugout and to stax separately. An
   outside sign-in provider (Keycloak, Authentik) is only an optional way to
   sign in to one install, never a shared user store.
8. **Live data moves by import script.** Each app gets a script that imports
   its live data into the new shape when its tier comes, tested on a copy
   first.
9. **One soft-delete rule, plus "delete my data" and export.** Every app
   table follows the same soft-delete rule, and Sane offers a "delete my
   data" action and an export that cover Sane's tables and each app's.
10. **Files live outside the database.** Photos, voice notes and other files
    sit in storage; tables keep only a reference to them.

### Where the code stands

The rules below already hold for Sane's tables except where this list says
otherwise. Each gap is closed by its own pull request.

- Sane's tables sit in the default schema, and app tables are told to use a
  name prefix (rule 4), not a schema of their own.
- Sane's tests and the default development setup run on SQLite.
- There is one Alembic history; apps and plugins have no track of their own
  and no way to declare the Sane version they need.
- Soft delete exists for users only; there is no "delete my data" action
  and no export yet.

## Table rules

Every new table, in sane-core or in an app, follows these rules. Older tables
that break one are listed under "Known exceptions" and are fixed only by a
migration of their own.

1. **Ids are UUIDs.** The primary key is `id`, a `String(36)` holding a UUID
   (`sane_core.database.UUIDMixin`, or `new_uuid()` as the default). New ids
   are UUIDv7 (decision 5); rows written before that keep their UUIDv4 ids,
   which stay valid. Ids are never sequential integers, so they don't leak counts and can be made
   before the row is written. A foreign key to an id is also `String(36)`.
2. **Times are time-zone aware, in UTC.** Every timestamp is
   `DateTime(timezone=True)` and is written as `datetime.now(UTC)`. Rows carry
   `created_at` and, when they change, `updated_at`
   (`sane_core.database.TimestampMixin`). SQLite hands back naive datetimes;
   read them as UTC.
3. **JSON is JSONB on Postgres.** A JSON column uses
   `sane_core.database.JSONDocument`, which is `JSONB` on Postgres and plain
   `JSON` on SQLite. Keep JSON for small, loosely shaped data (details,
   settings); anything you filter or join on gets a real column.
4. **App tables carry the app's prefix** (until decision 1 lands; then an
   app's tables move into the app's own schema). An app's tables are named
   `<app_prefix>_<name>` (`bugout_landmarks`, `stax_jobs`), using the
   `app_prefix` from the app's `pyproject.toml`. Sane's own tables have no
   prefix (`users`, `tenants`, `connections`), so the unprefixed names are
   Sane's and an app's tables never collide with Sane's or another app's.
5. **Group-owned rows point at the group.** A row that belongs to a group
   has `tenant_id`, a real foreign key to `tenants.id`, through
   `sane_core.tenancy.models.TenantScopedMixin`, and is read through
   `scope_to_tenant`.
6. **Names follow the naming convention.** Constraints and indexes are named
   by `sane_core.database.NAMING_CONVENTION` (`pk_<table>`,
   `fk_<table>_<column>_<referred table>`, `ix_...`, `uq_...`), so Alembic
   diffs are stable across databases.
7. **Every schema change is an Alembic migration** with a working downgrade
   and a test. `alembic check` runs in CI (`test_models_match_migrations`), so
   the models and the migrations must agree.
8. **Secrets are never stored in the clear.** A token or key Sane checks is
   stored as a hash; a credential Sane has to use again is encrypted
   (`sane_core.connections.crypto`).
9. **Keep rows people point at.** Deleting a person or an account is a soft
   delete (`deleted_at`), so what they did stays attributable.

### Known exceptions

- `themes.tokens` and `dev_audit_log.request_params` are plain `JSON` columns
  from before rule 3.
- `personas.persona_id` is an app-chosen `String(100)` key, not a UUID.
- `sane_config` is a single-row table keyed by the integer `1`.

## Users (`users`)

| Column | Type | Notes |
|---|---|---|
| `id` | `String(36)` | UUID |
| `email` | `String(255)` | unique, stored lower-case |
| `hashed_password` | `String(255)`, null | Argon2id; null for OAuth and magic-link accounts |
| `email_verified_at` | timestamp, null | when a provider or magic link proved the email |
| `is_sane_admin` | bool | Sane super admin |
| `display_name` | `String(200)`, null | shown in the UI; null means show the email |
| `preferred_language` | `String(35)`, null | BCP-47 tag; null means no preference |
| `deleted_at` | timestamp, null | soft delete |
| `created_at`, `updated_at` | timestamp | |

**Preferred language.** A BCP-47 tag (`en`, `es-MX`, `fr-CA`) whose language
is one Sane ships UI strings for: `en`, `es`, `fr`
(`sane_core.users.languages.SUPPORTED_LANGUAGES`). It is stored in canonical
case (`es-MX`). Anything else is refused with a 422.

**Soft delete.** `sane_core.users.service.soft_delete_user` sets
`deleted_at`, ends the user's sessions and revokes open invites to their
email. After that:

- no sign-in method opens a session for them: `create_session` and
  `get_or_create_user_by_verified_email` raise `AccountDeletedError`
  (`account_deleted`, 403), and password login answers its usual neutral 401;
- a leftover session token no longer authenticates;
- they can't be invited to a group (`account_deleted`);
- their row and every row pointing at it (memberships, connections, content)
  are kept, and their email stays taken.

The user reads and changes their own profile through `GET` and `PATCH`
`/api/v1/auth/me` (`display_name`, `preferred_language`).

## Connections (`connections`)

A connection is a stored credential for an outside service (a GitHub token,
an LLM key, a Google OAuth grant). It belongs to a user, a group or the app.

| Column | Type | Notes |
|---|---|---|
| `owner_kind` | `String(16)` | `user`, `group` or `app` |
| `owner_id` | `String(100)` | a `users.id`, a `tenants.id`, or the app's id (`bugout`) |
| `provider_type`, `name` | | unique per owner |
| `encrypted_credentials` | text | Fernet ciphertext of a JSON document |
| `key_version` | int | which configured key encrypted it |
| `scope`, `health_status`, `last_used_at` | | |

`owner_id` points at a different table for each kind, so it has no foreign
key; `create_connection` checks a user or group owner exists. Service
functions take `owner=` as a `User` (that user) or a
`sane_core.connections.service.ConnectionOwner` (`.user(id)`, `.group(id)`,
`.app(id)`).

**Keys and rotation.** `CONNECTIONS_MASTER_KEY` is key version 1.
`CONNECTIONS_KEYS` adds more as `'<version>:<key>'` pairs
(`2:<key>,3:<key>`). The highest version encrypts new secrets, and each
secret is decrypted with the version it records. To rotate:

1. add a key with a higher version to `CONNECTIONS_KEYS` and restart;
2. run `python -m sane_core.cli connections rotate-keys`, which re-encrypts
   every older secret with the new key and lists any it couldn't read;
3. remove an old key only once no row uses its version.

Sane refuses to start with no key at all (outside `ENV=test`), and a startup
error never prints a key.

## Service keys (`service_keys`)

API keys for Helm, app-to-app calls and devices
(`sane_core.service_keys`). A key looks like `sane_<prefix>_<secret>` and is
shown once, when it is issued.

| Column | Type | Notes |
|---|---|---|
| `name` | `String(200)` | what it is for |
| `owner_kind`, `owner_id` | | `app` (the app's id; works in any group) or `group` (a `tenants.id`; works only there) |
| `prefix` | `String(16)` | 12 hex characters from the key, unique; shown in lists |
| `key_hash` | `String(64)` | SHA-256 of the whole key, unique; the key itself is never stored |
| `permissions` | JSONB | registered permission keys from `sane_core.access` |
| `expires_at`, `revoked_at`, `last_used_at` | timestamp, null | |
| `created_by_id` | FK `users.id`, null | |

A key has 256 bits of randomness, so a fast hash is enough. A route takes a
key with the `require_service_permission("<permission>")` dependency, which
reads `Authorization: Bearer sane_...`, answers 401 (`service_key_invalid`)
for a missing, unknown, revoked or expired key and 403 when the key lacks the
permission. An app key may name the group it works in with the
`X-Sane-Group` header; a group's key works only in its own group.

## Audit log (`audit_events`)

An append-only record of changes (`sane_core.audit`). Write a row with
`record_audit(db, action=..., actor=..., ...)` from the service function
that makes the change, in the same transaction.

| Column | Type | Notes |
|---|---|---|
| `occurred_at` | timestamp | |
| `actor_kind`, `actor_id` | | who did it: `user`, `service_key` or `system` |
| `acting_as_kind`, `acting_as_id` | null | whom they acted as (a key's app or group; an admin's persona) |
| `tenant_id` | null | the group it happened in |
| `action` | `String(100)` | `<thing>.<verb>`: `user.delete`, `connection.create` |
| `target_kind`, `target_id` | null | what it was done to |
| `request_id` | null | from `sane_core.audit.request_id_var` when something sets it |
| `details` | JSONB, null | small context, never secrets |

The ids are plain strings, not foreign keys (an exception to rule 5), so the
history outlives the users, groups and keys it names. The ORM refuses to
update or delete a row. `record_audit` drops any `details` key whose name
looks like a secret and refuses details over 2000 characters.

Sane records these today: `user.profile.update`, `user.delete`,
`connection.create`, `connection.update`, `connection.delete`,
`connections.rotate_keys`, `service_key.issue`, `service_key.revoke`,
`membership.request`, `membership.approve`, `membership.decline`.

## Admin pages and API (no new table)

Read and manage routes over the tables above (`sane_core.admin`), and the
screens under `/admin` in `core/frontend` that use them. Two group
permissions guard the group pages: `audit.view` and `service_keys.manage`.
The `admin` role has both; `member` and `viewer` have neither. A Sane admin
passes every check, as before.

Every list is paged on the server: `limit` (1 to 100, default 25) and
`offset`, answered as `{items, total, limit, offset}`.

| Route | Who | What |
|---|---|---|
| `GET /api/v1/admin/access` | any signed-in user | whether they are a Sane admin, the active group, the permissions they hold there, and the registered permissions and roles; the screens use it to show only the pages a user may open |
| `GET /api/v1/admin/users` | Sane admin | search (`q`, email or name), `status` (`active`, `deleted`, `all`), `sort` and `order` |
| `GET /api/v1/admin/users/{id}` | Sane admin | one user and every group they belong to or asked to join |
| `DELETE /api/v1/admin/users/{id}` | Sane admin | `soft_delete_user`, audited as `user.delete`; refuses the caller's own account (409 `cannot_delete_self`) |
| `GET /api/v1/admin/audit` | Sane admin | every row, newest first; filters `group_id`, `action`, `actor`, `since`, `until` |
| `GET /api/v1/admin/service-keys` | Sane admin | app keys |
| `POST /api/v1/admin/service-keys` `{name, app_id, permissions, expires_at?}` | Sane admin | issues an app key; the answer holds the whole key once |
| `POST /api/v1/admin/service-keys/{id}/revoke` | Sane admin | revokes an app key |
| `GET /api/v1/groups/{id}/audit` | `audit.view` in that group | the group's rows only (`tenant_id` is the group), same filters |
| `GET /api/v1/groups/{id}/service-keys` | `service_keys.manage` in that group | the group's keys only |
| `POST /api/v1/groups/{id}/service-keys` `{name, permissions, expires_at?}` | `service_keys.manage` in that group | issues a group key; each permission must be one the caller holds in the group |
| `POST /api/v1/groups/{id}/service-keys/{key_id}/revoke` | `service_keys.manage` in that group | revokes one of the group's keys; another group's key answers 404 |

Others get 403 (`admin_required` or `not_allowed`); someone outside the group
gets 404 `group_not_found`, as with the other group routes. The audit
`action` filter matches exactly, or as a prefix when it ends with a dot
(`membership.`); `actor` matches a user's id or email; `since` counts and
`until` doesn't. Issuing and revoking a key go through `issue_service_key`
and `revoke_service_key`, so both are audited (`service_key.issue`,
`service_key.revoke`). Members, invites and join requests keep their
existing routes below.

The screens: `/admin` lists the pages the user may open, and Settings links
to the same list under Administration. Users is for Sane admins; Members,
Audit log and Service keys follow the permissions above in the active group
(a Sane admin also sees every audit row and the app keys). Users, Members
and Audit log have a Print button and a print stylesheet that drops the
shell and the paging controls and prints the rows on screen. The pages'
text is plain English kept at the top of each page file for now; it moves
to the translation catalog later.

## Sign-up gate (no table)

Who may get an account at all (`sane_core.auth.signup`), set by
configuration:

| Setting | Values |
|---|---|
| `SIGNUP_MODE` | `open` (default), `allowlist`, `invite_only` |
| `SIGNUP_ALLOWED_EMAILS` | comma-separated addresses, for `allowlist` |
| `SIGNUP_ALLOWED_DOMAINS` | comma-separated domains, for `allowlist`; exact match (`example.com` doesn't cover `mail.example.com`) |

`allowlist` with both lists empty is a startup error (that is
`invite_only`). The gate runs only where an account is **created**: password
register, and `get_or_create_user_by_verified_email` (magic link, Google,
Microsoft) just before it makes a new user. Signing in to an account that
already exists is never gated, so closing sign-ups locks nobody out; delete
an account to remove someone.

| Mode | Who gets an account |
|---|---|
| `open` | anyone |
| `allowlist` | a **proved** email on the list, or someone holding an invite |
| `invite_only` | someone holding an invite |

- **Proved email:** a magic link, Google (`email_verified`), a Microsoft
  personal account, or a Microsoft token with `xms_edov`. A Microsoft work or
  school email without `xms_edov` is set by that tenant's admin and proves
  nothing (`email_verified=False` on `get_or_create_user_by_verified_email`).
- **Holding an invite:** with a proved email, any open invite (not accepted,
  revoked or expired) to that address. A password sign-up proves nothing
  about its email, so in a closed mode it must send that invite's token as
  `invite_token` on `POST /api/v1/auth/register`; the list alone never admits
  a password sign-up.
- **Refusals** are one error, `signup_not_allowed` (403, "Sign-ups are closed
  here."), whatever the reason. In a closed mode password register checks the
  gate before it checks for a taken email, so it doesn't say which emails
  have accounts. The OAuth callback sends a refused sign-up to
  `/login?notice=signup_closed`.

Apps that create users themselves call
`check_signup_allowed(db, email=..., email_verified=..., invite_token=...)`
first, or go through `get_or_create_user_by_verified_email`.

## Join requests (`memberships`, no new table)

A signed-in user can ask to join a group by its handle; a group admin
approves or declines. A request is a `memberships` row with
`status='pending'` and role `member`, so it uses the same one-row-per-person
rule and the same permission checks as everything else. Only `approved`
grants access.

| Route | Who | Does |
|---|---|---|
| `POST /api/v1/groups/join-requests` `{slug}` | any signed-in user | asks; 201 with `status: pending`. Asking again while pending returns it unchanged; a member gets `already_member` (409); an unknown handle `group_not_found` (404) |
| `GET /api/v1/groups/{id}/join-requests` | `members.manage` | pending requests, oldest first (`user_id`, `email`, `requested_at`) |
| `POST /api/v1/groups/{id}/join-requests/{user_id}/approve` `{role?}` | `members.manage` | `pending` → `approved` with `role` (default `member`); only a group admin can let someone in as `admin` |
| `POST /api/v1/groups/{id}/join-requests/{user_id}/decline` | `members.manage` | `pending` → `removed` |

Approving or declining anything but a pending request is
`join_request_not_found` (404); approving a deleted account is
`account_deleted`. Someone declined or removed may ask again (the row goes
back to `pending`). Each request, approval and decline writes an audit row
(`membership.request`, `membership.approve` with the role,
`membership.decline`). Service functions: `request_to_join`,
`list_join_requests`, `approve_join_request`, `decline_join_request` in
`sane_core.tenancy.groups`.

## Active group and the switcher (`sessions.active_tenant_id`)

Each sign-in session remembers one active group. `GET /api/v1/groups` lists
the caller's approved groups with `active_group_id`; `PUT
/api/v1/groups/active` `{group_id}` switches it (`null` clears it) and
refuses a group the caller isn't an approved member of (`not_a_member`).

The console shows this as the group switcher in the sidebar
(`components/shell/Group_Switcher.tsx`): a labelled select of the user's
groups plus "No group selected". Choosing one calls `PUT /groups/active` and
refreshes the route, so pages read the new group. It shows nothing for
someone in no group. An app's own frontend can reuse `lib/api/groups.ts`
(`listMyGroups`, `setActiveGroup`) or the `GroupSwitcherView` component.
