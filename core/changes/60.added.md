**Change your password** on the account page, or with `POST /api/v1/auth/me/password`
(`current_password` and `new_password`). The current password is required; a wrong one
is a 403 `wrong_password`, recorded as `user.password.change_fail`. On success every other
sign-in ends, this one stays, and `user.password.change` is recorded. An account that signs
in without a password gets a 409 `no_password`. Limited like login, per IP and per user
(`RATE_LIMIT_PASSWORD_CHANGE`, `10/minute;100/hour`).
