"""Adapter: the roles as Django's groups, their commands as Django's permissions (UI-04).

A role is a group; each account points at exactly one (`Account.role`). A custom role holds one
permission `run_<command key>` per command it grants, all of the content type of `CommandRight`;
the fixed roles hold none, their commands follow the levels. `sync` keeps one permission per
command a role can grant, so that the catalog stays the one source.
"""

from collections.abc import Callable, Iterable
from typing import Any

from app.kernel.errors import DomainError
from app.kernel.requester import ADMIN, FIXED_ROLES
from app.modules.accounts.domain.role import RoleSummary
from app.platform import once
from app.platform.orm import retried, retrying

# Django is imported inside the methods, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415

_PREFIX = "run_"


class DjangoRoleStore:
    """The roles through the Django ORM.

    Args:
        ready: Sets Django up and migrates its database, once per process.
        grantable: The keys of the commands a custom role can grant, for `sync`.
    """

    def __init__(self, ready: Callable[[], None], grantable: Iterable[str] = ()) -> None:
        self._ready = ready
        self._grantable = frozenset(grantable)
        self._synced = False

    def _prepared(self) -> None:
        self._ready()
        if not self._synced:
            # Once per process, no part of any change: in a request after its commit (DAT-11).
            # Until then a missing permission only means that no role grants that command yet.
            once.after_commit(self.sync)
            self._synced = True

    def sync(self) -> None:
        """Writes a permission for each command a role can grant and removes those of commands gone.

        Two processes may do it at once: a permission written twice is written once.
        """
        self._ready()
        from django.contrib.auth.models import Permission

        kind = _kind()
        present = set(
            Permission.objects.filter(content_type=kind).values_list("codename", flat=True)
        )
        wanted = {_PREFIX + key for key in self._grantable}
        for attempt in retrying():
            with attempt:
                Permission.objects.bulk_create(
                    [
                        Permission(content_type=kind, codename=code, name=f"Can run {code[4:]}")
                        for code in sorted(wanted - present)
                    ],
                    ignore_conflicts=True,
                )
                Permission.objects.filter(content_type=kind, codename__in=present - wanted).delete()

    def roles(self) -> tuple[RoleSummary, ...]:
        """Returns every role."""
        self._prepared()
        return tuple(self._summary(group) for group in _counted())

    def get(self, name: str) -> RoleSummary | None:
        """Returns one role."""
        self._prepared()
        group = _counted().filter(name=name).first()
        return None if group is None else self._summary(group)

    def commands(self, name: str) -> tuple[str, ...]:
        """The keys of the commands a custom role grants; empty for a fixed or unknown role."""
        self._prepared()
        if name in FIXED_ROLES:
            return ()
        from django.contrib.auth.models import Permission

        codes = Permission.objects.filter(
            content_type=_kind(), group__name=name, codename__startswith=_PREFIX
        ).values_list("codename", flat=True)
        return tuple(sorted(code.removeprefix(_PREFIX) for code in codes))

    def create(self, name: str, commands: tuple[str, ...]) -> RoleSummary:
        """Creates a custom role.

        Raises:
            DomainError: The name was taken in the meantime (`role_exists`).
        """
        self._prepared()
        from django.contrib.auth.models import Group
        from django.db import IntegrityError

        try:
            for attempt in retrying():
                with attempt:
                    group = Group.objects.create(name=name)
                    group.permissions.set(_permissions(commands))
        except IntegrityError as error:
            raise DomainError("role_exists", role=name) from error
        return self._summary(_counted().get(pk=group.pk))

    def change(
        self, name: str, *, commands: tuple[str, ...], new_name: str | None = None
    ) -> RoleSummary:
        """Gives a custom role these commands, under a new name if one is given.

        Raises:
            DomainError: The new name was taken in the meantime (`role_exists`).
        """
        self._prepared()
        from django.contrib.auth.models import Group
        from django.db import IntegrityError

        group = Group.objects.get(name=name)

        def change() -> None:  # one transaction, run again after a conflict
            if new_name is not None and new_name != name:
                group.name = new_name
                group.save(update_fields=["name"])
            group.permissions.set(_permissions(commands))

        try:
            retried(change)
        except IntegrityError as error:
            raise DomainError("role_exists", role=new_name or name) from error
        return self._summary(_counted().get(pk=group.pk))

    def delete(self, name: str) -> None:
        """Deletes a custom role; its permissions stay for the other roles."""
        self._prepared()
        from django.contrib.auth.models import Group

        retried(Group.objects.filter(name=name).delete)

    def assign(self, account: str, role: str) -> None:
        """Gives the account the role; `admin` makes it an administrator, any other role not."""
        self._prepared()
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group

        found: Any = get_user_model().objects.get(username=account)  # Any (QUA-02): Django's model
        found.role = Group.objects.get(name=role)
        found.is_staff = found.is_superuser = role == ADMIN
        found.save(update_fields=["role", "is_staff", "is_superuser"])

    def _summary(self, group: Any) -> RoleSummary:  # Any (QUA-02): Django's group with its count
        fixed = group.name in FIXED_ROLES
        return RoleSummary(
            name=group.name,
            fixed=fixed,
            commands=() if fixed else self.commands(group.name),
            accounts=group.members,
        )


def _kind() -> Any:  # Any (QUA-02): Django's content type, known only once it is set up
    from django.contrib.contenttypes.models import ContentType

    from app.modules.accounts.adapters.models import CommandRight

    return ContentType.objects.get_for_model(CommandRight, for_concrete_model=False)


def _counted() -> Any:  # Any (QUA-02): a queryset of Django's groups
    from django.contrib.auth.models import Group
    from django.db.models import Count

    return Group.objects.annotate(members=Count("accounts"))


def _permissions(commands: tuple[str, ...]) -> Any:  # Any (QUA-02): a queryset of permissions
    from django.contrib.auth.models import Permission

    return Permission.objects.filter(
        content_type=_kind(), codename__in=[_PREFIX + key for key in commands]
    )
