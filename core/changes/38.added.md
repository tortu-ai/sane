**Two-step sign-in with an authenticator app** under `/api/v1/auth/two-step`:
turn it on (a setup key and an `otpauth://` link), confirm with a first code,
get ten single-use recovery codes shown once, make new ones, turn it off, and
the second step of sign-in (`/two-step/verify`). The Account page has a
Two-step section and sign-in has a code step with a recovery-code option.
New tables `totp_authenticators` and `two_step_recovery_codes` and the column
`sessions.two_step_pending` (migration `7b1e2c3d4f50`). New dependency: pyotp
(MIT).
