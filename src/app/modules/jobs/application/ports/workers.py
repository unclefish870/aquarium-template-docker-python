"""Ports for how items are processed: workers (DAT-11) and interruption by signals (DAT-10)."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager
from typing import Protocol


class Workers(Protocol):
    """Runs a function over items, one after another or in parallel."""

    def map[T, R](
        self, function: Callable[[T], R], items: Iterable[T], stop: Callable[[], bool]
    ) -> Iterator[R]:
        """Applies the function to the items and yields the results in the items' order.

        Args:
            function: Picklable when the workers are processes.
            items: The items.
            stop: Asked before each item is started; once it is true, no further item starts and
                the items already running are finished.

        Returns:
            The results of the items that were started.
        """
        ...


class Interruption(Protocol):
    """Ctrl+C and SIGTERM (`docker stop`) during a job."""

    def watch(self) -> AbstractContextManager[Callable[[], bool]]:
        """While the block runs, a signal only sets a flag instead of ending the program.

        Returns:
            A context with a function that tells whether a signal came.
        """
        ...
