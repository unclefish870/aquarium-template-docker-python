"""The fake of the example module's exclusion store (QUA-09); the contract test keeps it honest."""

from dataclasses import replace

from app.modules.example import Exclusion, ExclusionExistsError, ExclusionNotFoundError


class InMemoryExclusionStore:
    """Exclusions in memory, by name."""

    def __init__(self) -> None:
        self._exclusions: dict[str, Exclusion] = {}

    def page(self, limit: int | None, after: str | None = None) -> tuple[Exclusion, ...]:
        found = [self._exclusions[n] for n in sorted(self._exclusions) if n > (after or "")]
        return tuple(found if limit is None else found[:limit])

    def get(self, name: str) -> Exclusion | None:
        return self._exclusions.get(name)

    def add(self, exclusion: Exclusion) -> Exclusion:
        if exclusion.name in self._exclusions:
            raise ExclusionExistsError("exclusion_exists", exclusion=exclusion.name)
        self._exclusions[exclusion.name] = exclusion
        return exclusion

    def remove(self, name: str) -> None:
        if self._exclusions.pop(name, None) is None:
            raise ExclusionNotFoundError("exclusion_not_found", exclusion=name)

    def patterns(self) -> tuple[str, ...]:
        return tuple(self._exclusions[n].pattern for n in sorted(self._exclusions))

    def forget_owner(self, owner: str) -> int:
        changed = 0
        for name, item in list(self._exclusions.items()):
            if item.owner == owner:
                self._exclusions[name] = replace(item, owner=None)
                changed += 1
        return changed
