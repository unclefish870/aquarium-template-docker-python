"""Counts that every process of the program shares, such as the API calls per minute (UI-18).

They live in Django's cache `default` (platform/django_setup.py) under names that start with
`COUNT`. Counting up is atomic, so no call is lost and none is counted twice.
"""

from collections.abc import Callable

from app.kernel.errors import AdapterError

# What the names of the counts start with: the cache may keep them apart from its other entries.
COUNT = "count:"
# How often a count is tried again when its entry went between `add` and `incr`.
_TRIES = 3


def counted(key: str, seconds: int, first: Callable[[], int] = lambda: 0) -> int:
    """Counts one up and returns the sum, atomic over every process that shares the cache.

    Args:
        key: The count's name, starting with `COUNT`.
        seconds: How long a new count is kept.
        first: What a count the cache does not hold yet starts from, such as a saved one.

    Returns:
        The sum with this one.

    Raises:
        AdapterError: The cache failed, or the count went again and again before it was counted.
    """
    from django.core.cache import caches  # noqa: PLC0415 - Django is set up

    if not key.startswith(COUNT):
        raise ValueError(f"a count's key starts with {COUNT!r}: {key}")
    cache = caches["default"]
    for _ in range(_TRIES):
        if cache.add(key, 0, seconds) and (start := first()):
            cache.incr(key, start)
        try:
            return int(cache.incr(key))
        except ValueError:  # it expired or made room between `add` and `incr`: once more
            continue
    raise AdapterError("count_failed", count=key.removeprefix(COUNT))
