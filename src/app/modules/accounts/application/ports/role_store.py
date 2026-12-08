"""Port of the accounts module: the roles and which account has which (UI-04)."""

from typing import Protocol

from app.modules.accounts.domain.role import RoleSummary


class RoleStore(Protocol):
    """The roles: the fixed ones and the custom ones, each with the commands it grants."""

    def roles(self) -> tuple[RoleSummary, ...]:
        """Returns every role, in no particular order."""
        ...

    def get(self, name: str) -> RoleSummary | None:
        """Returns one role, `None` if it does not exist."""
        ...

    def create(self, name: str, commands: tuple[str, ...]) -> RoleSummary:
        """Creates a custom role that grants these commands.

        Raises:
            DomainError: The name is taken (`role_exists`).
        """
        ...

    def change(
        self, name: str, *, commands: tuple[str, ...], new_name: str | None = None
    ) -> RoleSummary:
        """Gives a custom role these commands instead of its own, under a new name if one is given.

        Raises:
            DomainError: The new name is taken (`role_exists`).
        """
        ...

    def delete(self, name: str) -> None:
        """Deletes a custom role that no account has."""
        ...

    def assign(self, account: str, role: str) -> None:
        """Gives an existing account an existing role; `admin` makes it an administrator."""
        ...


class RoleValues(Protocol):
    """The settings values of scope `role` (FMT-07), which follow a custom role's name."""

    def forget_role(self, role: str) -> None:
        """Removes the values of a deleted role."""
        ...

    def rename_role(self, role: str, name: str) -> None:
        """Moves the values of a role to its new name."""
        ...


class RoleHolders(Protocol):
    """What holds a custom role by its name besides the accounts: the accesses from outside."""

    def holding(self, role: str) -> int:
        """How many hold the role."""
        ...

    def rename_role(self, role: str, name: str) -> None:
        """Moves whatever holds the role to its new name."""
        ...


class _NoHolders:
    """Without accesses from outside, only accounts hold a role."""

    def holding(self, role: str) -> int:  # noqa: ARG002 - the port's signature
        return 0

    def rename_role(self, role: str, name: str) -> None:
        """Nothing to move."""


NO_HOLDERS: RoleHolders = _NoHolders()
