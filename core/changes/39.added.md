**Admin pages** at `/admin`: users (Sane admins), group members, invites and
join requests, the audit log and service keys, with sortable, paged tables on
TanStack Table, confirm dialogs, a key shown once on issue and a print view
for the users, members and audit lists. New routes under `/api/v1/admin` and
`/api/v1/groups/{id}/audit|service-keys` back them, guarded by the new
`audit.view` and `service_keys.manage` group permissions.
