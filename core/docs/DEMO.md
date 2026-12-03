# Demo mode

A demo site (for example `demo.bugout.report`) runs an app's own code with
fake data that resets itself. Sane gives every app that mode with one
setting, `DEMO`, instead of each app hand-rolling it.

With `DEMO=true`:

- every page shows a banner, "Demo: data resets every 6 hours" (the gap comes
  from `DEMO_RESET_CRON`);
- the login page offers a one-click **Try the demo** button that signs the
  visitor in as the demo user, with the demo group active;
- the job worker wipes the demo data and seeds it again on `DEMO_RESET_CRON`;
- `python -m sane_core.cli demo seed` and `demo reset` do the same by hand.

With `DEMO` off (the default) none of this exists: no banner, no button, and
`POST /api/v1/auth/demo` is not even mounted (a 404).

## Settings

| Setting | Default | What it does |
|---|---|---|
| `DEMO` | `false` | Turns demo mode on. Set it on the demo site only. |
| `DEMO_RESET_CRON` | `0 */6 * * *` | When the worker resets the demo data (cron, UTC; a sixth field adds seconds). A bad expression stops startup. |
| `DEMO_ALLOW_PRODUCTION_RESET` | `false` | Lets the reset run with `ENV=production`. See the next section. |

### Production

A demo site is a public site, so it runs with `ENV=production` (https,
secure cookies, no API docs). The reset deletes rows, so with
`ENV=production` it refuses to run unless `DEMO_ALLOW_PRODUCTION_RESET=true`
is set as well. A demo site sets all three:

```
ENV=production
DEMO=true
DEMO_ALLOW_PRODUCTION_RESET=true
```

No other production install should ever set `DEMO_ALLOW_PRODUCTION_RESET`.

The demo sign-in counts as a sign-in method. A demo site may turn
passwords off (`AUTH_PASSWORD_ENABLED=false`) and configure no Google,
Microsoft or magic link: the settings check and the startup check both
accept it, because visitors still sign in with "Try the demo".
`DEMO_ALLOW_PRODUCTION_RESET` alone does nothing: the reset also needs
`DEMO`. Seeding (which only adds rows) needs `DEMO` but not the production
setting.

Even with both set, the reset deletes **only demo data** (see "What is demo
data" below), so an operator's own account on the demo site survives it.

Two more settings suit a demo site: `SIGNUP_MODE=invite_only`, so visitors use
the demo account instead of making real ones, and a `RATE_LIMIT_LOGIN` that
fits public traffic (the demo sign-in shares the login rate limit).

## Run a demo site

1. Set the variables above and `JOBS_MODULES` (the module that registers the
   app's seeder, below).
2. Deploy as usual: the backend runs the migrations.
3. Seed once: `python -m sane_core.cli demo seed`. Running it again when the
   data is there changes nothing, so a deploy script can always run it.
4. Run the job worker (`python -m sane_core.cli jobs worker`, the `worker`
   compose service). It resets the data on `DEMO_RESET_CRON`.

Before the first seed the **Try the demo** button answers "The demo isn't
ready yet" (`demo_not_seeded`, 503).

To remake the data now: `python -m sane_core.cli demo reset`. Both commands
take `--seed N` to make a different but still repeatable set.

## What the seed makes

`sane_core.demo.seed_demo` makes, through the same service functions the API
uses (`create_user`, `update_profile`, `create_group`, `request_to_join`,
`approve_join_request`, `create_post`):

- three demo users, `demo@example.com` (the one-click sign-in user and the
  group's admin), `demo2@example.com` and `demo3@example.com`. `example.com`
  is reserved for examples (RFC 2606), so no real mailbox is ever used. They
  have no password and are not Sane admins. Everyone shares them, so while
  `DEMO` is on they need no two-step sign-in for admin permissions and can't
  turn it on (`two_step_demo_account`): one visitor's authenticator app
  would lock everyone else out;
- the demo group, handle `demo`, with the other two as approved members;
- two published posts for each user;
- then every app's and plugin's seeder, in order.

Names and posts come from [polyfactory](https://polyfactory.litestar.dev/)
(MIT) with [Faker](https://faker.readthedocs.io/) (MIT), seeded with a fixed
number (`DEMO_SEED`), so every run makes the same data.

Each seed and wipe writes an audit row (`demo.seed`, `demo.wipe`).

## Add an app's demo rows

Register a seeder from a module listed in `JOBS_MODULES` (the worker and the
`demo` CLI both import those modules):

```python
# bugout/demo.py, listed in JOBS_MODULES
from polyfactory import Use
from polyfactory.factories.pydantic_factory import ModelFactory
from sqlalchemy import delete

from sane_core.demo import DemoContext, DemoScope, register_demo_seeder

from bugout.models import Landmark, LandmarkCreate
from bugout.service import create_landmark


class LandmarkFactory(ModelFactory[LandmarkCreate]):
    name = Use(lambda: LandmarkFactory.__faker__.street_name())


async def seed(db, ctx: DemoContext) -> None:
    LandmarkFactory.seed_random(ctx.seed)  # same seed, same rows
    for values in LandmarkFactory.batch(5):
        await create_landmark(db, group=ctx.group, author=ctx.owner, values=values)


async def wipe(db, scope: DemoScope) -> None:
    # Only needed for rows Sane can't delete on its own (see below).
    await db.execute(delete(Landmark).where(Landmark.author_id.in_(scope.user_ids)))


register_demo_seeder("bugout", seed, wipe=wipe)
```

`DemoContext` has `group` (the demo group), `users` (the demo users;
`owner` is `users[0]`, the sign-in user) and `seed`. Use the normal service
functions so demo rows follow the same rules as real ones.

A plugin returns a `DemoSeeder(seed=..., wipe=...)` from
`BasePlugin.demo_seeder()` instead; it runs after the apps' seeders, under
the plugin's id, only while the plugin is loaded.

## What is demo data

The seed marks every user and group it makes in the `demo_marks` table. The
reset deletes:

- the marked users and groups;
- every group whose members are all demo users (groups visitors made while
  signed in as a demo user). A group a real person has joined or asked to
  join is kept, unless it is the marked demo group;
- what hangs off them.

In order: each seeder's `wipe` (apps in reverse order, then plugins); every
row on Sane's metadata whose `tenant_id` points at a demo group without
`ON DELETE CASCADE` (every `TenantScopedMixin` table, so an app's group-owned
rows need no `wipe` of their own) and personas; the demo users' and groups'
connections and the groups' service keys; the groups (memberships and
invites go with them); the users (sessions, posts, themes and other rows with
`ON DELETE CASCADE` go with them).

An app needs a `wipe` only for rows that would block those deletes: rows
keyed to a demo user by a foreign key without `ON DELETE CASCADE`, or tables
outside Sane's SQLAlchemy metadata. A missing one makes the reset fail
loudly (a foreign-key error), and nothing is deleted.

Demo users are deleted outright, not soft-deleted (an exception to the data
model's rule 9), so their addresses are free for the next seed. Audit rows
stay, because the audit log is append-only. The wipe and the seed run in one
transaction behind a Postgres advisory lock, so a reset never half-happens
and two never overlap. Visitors signed in during a reset are signed out (their
sessions belong to the deleted users).

## Where the code is

| Path | What |
|---|---|
| `sane_core/demo/service.py` | `seed_demo`, `wipe_demo`, `reset_demo`, the guards |
| `sane_core/demo/registry.py` | `register_demo_seeder`, `DemoContext`, `DemoScope` |
| `sane_core/demo/factories.py` | polyfactory factories for Sane's own demo rows |
| `sane_core/demo/jobs.py` | the `sane:demo_reset` periodic task |
| `sane_core/demo/banner.py` | the banner facts on `GET /api/v1/auth/providers` (`demo`) |
| `sane_core/auth/demo.py` | `POST /api/v1/auth/demo`, the one-click sign-in |
| `sane_core/cli/demo.py` | `demo seed` and `demo reset` |
| `frontend/components/demo/` | the banner (root layout) and the login button |
| `frontend/lib/demo.ts` | the banner and button wording |

## Limits in this version

- The banner and button text is plain English in `frontend/lib/demo.ts`:
  there is no translations system on this branch yet. It moves to
  translation keys when one lands.
- The demo users can do anything a group admin or member can, inside the
  demo group, until the next reset.
- The reset runs on the worker's clock; the banner's "every N hours" is the
  gap between the next two runs of `DEMO_RESET_CRON`.
