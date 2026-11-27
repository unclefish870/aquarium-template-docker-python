"""Port to the stored exclusions: a table in the program database (DAT-03)."""

from typing import Protocol

from app.modules.example.domain.exclusion import Exclusion


class ExclusionStore(Protocol):
    """The exclusions of `run checksum`; every method is one transaction."""

    def page(self, limit: int | None, after: str | None = None) -> tuple[Exclusion, ...]:
        """The exclusions by name, those after `after` only, at most `limit`."""
        ...

    def get(self, name: str) -> Exclusion | None:
        """The exclusion, `None` if there is none of this name."""
        ...

    def add(self, exclusion: Exclusion) -> Exclusion:
        """Stores a new exclusion and returns it as stored.

        Raises:
            ExclusionExistsError: The name is taken.
        """
        ...

    def remove(self, name: str) -> None:
        """Deletes the exclusion.

        Raises:
            ExclusionNotFoundError: There is none of this name.
        """
        ...

    def patterns(self) -> tuple[str, ...]:
        """The patterns of every exclusion, for one run."""
        ...

    def forget_owner(self, owner: str) -> int:
        """Clears `owner` on every exclusion of a deleted account; returns how many changed."""
        ...
