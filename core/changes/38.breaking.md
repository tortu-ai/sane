**Admins need two-step sign-in.** A Sane super admin, or a group admin using
an admin permission, gets 403 `two_step_setup_required` from admin-only
routes until they turn two-step on (the screens send them to Account).
`TWO_STEP_REQUIRED_FOR_ADMINS=false` turns this off with `ENV=test` or
`development` only; production refuses to start with it. Apps can mark their
own permissions admin-only with `add_permission(..., admin=True)`. Login and
magic-link verify may now answer `{"two_step_required": true}` instead of the
user.
