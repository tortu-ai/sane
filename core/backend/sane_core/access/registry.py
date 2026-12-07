# SPDX-License-Identifier: Apache-2.0
"""What each role may do: the permission and role registry.

Permissions and roles are declared in code, once per install, and apps add
their own at startup. The registry refuses a duplicate or clashing name and
says who already owns it, so two apps (or an app and Sane) can never quietly
mean different things by the same role.

Rules:

* Sane's own keys are plain (``admin``, ``members.invite``). An app's keys must
  start with its own id and a dot (``bugout.responder``,
  ``bugout.landmarks.edit``).
* A role may only be given permissions that are registered.
* Registering the same thing twice with the same definition is a no-op, so an
  app's startup code can run more than once.
* A permission registered with ``admin=True`` is admin-only: using it needs
  two-step sign-in (:func:`sane_core.access.check_permission` enforces that
  while ``TWO_STEP_REQUIRED_FOR_ADMINS`` is on). Sane's ``group.edit``,
  ``members.invite``, ``members.manage``, ``audit.view`` and
  ``service_keys.manage`` are admin-only.
* An app or plugin can give its own permissions to a role it doesn't own,
  Sane's ``admin`` and ``member`` included, with :meth:`AccessRegistry.grant`.
  It can't give away anyone else's permissions.
"""

from __future__ import annotations

from dataclasses import dataclass

SANE = "sane"


class AccessClashError(ValueError):
    """A permission or role key is taken, misnamed, or refers to something unknown."""


@dataclass(frozen=True)
class PermissionSpec:
    key: str
    owner: str
    label_key: str
    #: Admin-only: using it needs two-step sign-in.
    admin: bool = False


@dataclass(frozen=True)
class RoleSpec:
    key: str
    owner: str
    label_key: str
    permissions: frozenset[str]


# Sane's own permissions, for group screens and member management.
SANE_PERMISSIONS: tuple[str, ...] = (
    "group.view",  # see the group and its name
    "group.edit",  # rename the group, change its settings
    "members.view",  # see who is in the group
    "members.invite",  # invite people to join
    "members.manage",  # change roles, remove members
    "audit.view",  # read the group's audit log
    "service_keys.manage",  # list, issue and revoke the group's service keys
)

# Sane's admin-only permissions: using one needs two-step sign-in.
SANE_ADMIN_PERMISSIONS: frozenset[str] = frozenset(
    {"group.edit", "members.invite", "members.manage", "audit.view", "service_keys.manage"}
)

# Sane's roles, which every group has.
SANE_ROLES: dict[str, tuple[str, ...]] = {
    "admin": SANE_PERMISSIONS,
    "member": ("group.view", "members.view"),
    "viewer": ("group.view",),
}

ADMIN_ROLE = "admin"


class AccessRegistry:
    """Permissions and roles for one install."""

    def __init__(self, *, allow_group_overrides: bool = False) -> None:
        self._permissions: dict[str, PermissionSpec] = {}
        self._roles: dict[str, RoleSpec] = {}
        #: Whether a group may change what a role can do there
        #: (see :class:`~sane_core.tenancy.models.RolePermissionOverride`).
        self.allow_group_overrides = allow_group_overrides

    @classmethod
    def with_sane_defaults(cls, *, allow_group_overrides: bool = False) -> AccessRegistry:
        registry = cls(allow_group_overrides=allow_group_overrides)
        for key in SANE_PERMISSIONS:
            registry.add_permission(key, owner=SANE, admin=key in SANE_ADMIN_PERMISSIONS)
        for key, permissions in SANE_ROLES.items():
            registry.add_role(key, owner=SANE, permissions=permissions)
        return registry

    # -- registration --------------------------------------------------------

    @staticmethod
    def _check_name(kind: str, key: str, owner: str) -> None:
        if not key or key != key.strip() or " " in key:
            raise AccessClashError(f"{kind} key {key!r} is not a valid name.")
        if owner != SANE and not key.startswith(f"{owner}."):
            raise AccessClashError(
                f"{kind} {key!r} from {owner!r} must start with {owner + '.'!r}."
            )

    def add_permission(
        self, key: str, *, owner: str, label_key: str | None = None, admin: bool = False
    ) -> None:
        """Register a permission. ``admin=True`` makes it admin-only (needs two-step)."""
        self._check_name("Permission", key, owner)
        spec = PermissionSpec(key, owner, label_key or f"{owner}.permission.{key}", admin)
        existing = self._permissions.get(key)
        if existing is not None and existing != spec:
            raise AccessClashError(f"Permission {key!r} is already defined by {existing.owner!r}.")
        self._permissions[key] = spec

    def add_role(
        self,
        key: str,
        *,
        owner: str,
        permissions: tuple[str, ...] | list[str] | frozenset[str],
        label_key: str | None = None,
    ) -> None:
        self._check_name("Role", key, owner)
        unknown = sorted(set(permissions) - self._permissions.keys())
        if unknown:
            raise AccessClashError(
                f"Role {key!r} uses permissions that aren't registered: {', '.join(unknown)}."
            )
        spec = RoleSpec(key, owner, label_key or f"{owner}.role.{key}", frozenset(permissions))
        existing = self._roles.get(key)
        if existing is not None and existing != spec:
            raise AccessClashError(f"Role {key!r} is already defined by {existing.owner!r}.")
        self._roles[key] = spec

    def grant(
        self,
        role_key: str,
        permissions: tuple[str, ...] | list[str] | frozenset[str],
        *,
        owner: str,
    ) -> None:
        """Give *role_key* some of *owner*'s own permissions, on top of what it has.

        This is how a plugin lets Sane's roles use it: ``grant("admin",
        ["mail.manage"], owner="mail")``. Every permission must be registered
        and owned by *owner*, so nobody hands out someone else's permission.
        Granting what the role already has is a no-op.
        """
        role = self.role(role_key)
        for key in permissions:
            spec = self._permissions.get(key)
            if spec is None:
                raise AccessClashError(f"Permission {key!r} isn't registered.")
            if spec.owner != owner:
                raise AccessClashError(
                    f"{owner!r} can't grant {key!r}: it belongs to {spec.owner!r}."
                )
        added = frozenset(permissions) - role.permissions
        if added:
            self._roles[role_key] = RoleSpec(
                role.key, role.owner, role.label_key, role.permissions | added
            )

    # -- reading -------------------------------------------------------------

    def has_permission(self, key: str) -> bool:
        return key in self._permissions

    def is_admin_permission(self, key: str) -> bool:
        """True for a registered admin-only permission."""
        spec = self._permissions.get(key)
        return spec is not None and spec.admin

    def has_role(self, key: str) -> bool:
        return key in self._roles

    def role(self, key: str) -> RoleSpec:
        try:
            return self._roles[key]
        except KeyError:
            raise AccessClashError(f"Role {key!r} isn't registered.") from None

    def role_permissions(self, key: str) -> frozenset[str]:
        return self.role(key).permissions

    @property
    def roles(self) -> tuple[RoleSpec, ...]:
        return tuple(self._roles.values())

    @property
    def permissions(self) -> tuple[PermissionSpec, ...]:
        return tuple(self._permissions.values())


class _State:
    registry: AccessRegistry | None = None


def get_access_registry() -> AccessRegistry:
    """The install's registry; apps add their permissions and roles to it at startup."""
    if _State.registry is None:
        _State.registry = AccessRegistry.with_sane_defaults()
    return _State.registry


def reset_access_registry(registry: AccessRegistry | None = None) -> None:
    """Replace the install's registry (tests, or an app that builds its own)."""
    _State.registry = registry
