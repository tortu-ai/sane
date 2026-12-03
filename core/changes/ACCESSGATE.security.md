**Sign-up gate** (`sane_core.auth.signup`): `SIGNUP_MODE` = `open` (default,
unchanged behaviour) | `allowlist` | `invite_only`, with
`SIGNUP_ALLOWED_EMAILS` / `SIGNUP_ALLOWED_DOMAINS`, decides who may get an
account. It runs wherever an account is created: password register, magic
link, Google and Microsoft. The allowlist admits only a proved email (a
password sign-up or a Microsoft work/school email without `xms_edov` can't
match it); an open invite admits its email, and a password sign-up proves it
with the new `invite_token` field on `POST /api/v1/auth/register`. Every
refusal is `signup_not_allowed` (403), checked before the taken-email check,
so it reveals nothing about the list or existing accounts; a refused OAuth
sign-up lands on `/login?notice=signup_closed`. Existing accounts keep
signing in.
