**Join requests**: `POST /api/v1/groups/join-requests` with a group's
handle asks to join (a `pending` membership); people with `members.manage`
list them at `GET /api/v1/groups/{id}/join-requests` and approve (optionally
with a role; only an admin can grant admin) or decline them. Requests,
approvals and declines are written to the audit log
(`membership.request`, `membership.approve`, `membership.decline`).
