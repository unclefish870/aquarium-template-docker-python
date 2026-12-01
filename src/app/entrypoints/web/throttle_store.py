"""The sign-in throttle's state in Django's database (SEC-09), through the Django ORM.

Django is imported only when the store is used, so that bootstrap.py can build the site without it.
Every change is one transaction in `retrying()` (DAT-11): when two processes or threads change an
address at once, the later commit loses and runs again on the new state, so they change it one
after the other. `change` may run more than once and decides only from what it is given.
"""

from collections.abc import Callable

from app.entrypoints.web.protection import Failures
from app.platform.orm import retried, retrying


class DatabaseThrottleStore:
    """The table `web_signinthrottle`."""

    def change[T](
        self, address: str, change: Callable[[Failures | None], tuple[Failures | None, T]]
    ) -> T:
        """Reads, changes and stores the address's entry in one transaction."""
        from app.platform.models import SignInThrottle  # noqa: PLC0415 - the model needs Django set up

        for attempt in retrying():
            with attempt:
                row = SignInThrottle.objects.filter(address=address).first()
                entry = None
                if row is not None:
                    entry = Failures(row.failures, row.until, row.last, row.checking)
                new, result = change(entry)
                if new is None:
                    SignInThrottle.objects.filter(address=address).delete()
                elif new != entry:
                    SignInThrottle.objects.update_or_create(
                        address=address,
                        defaults={
                            "failures": new.count,
                            "until": new.until,
                            "last": new.last,
                            "checking": new.checking,
                        },
                    )
        return result

    # aquarium:begin block external-access
    def get(self, address: str) -> Failures | None:
        """Reads the address's entry, without a transaction of its own."""
        from app.platform.models import SignInThrottle  # noqa: PLC0415 - the model needs Django set up

        row = SignInThrottle.objects.filter(address=address).first()
        if row is None:
            return None
        return Failures(row.failures, row.until, row.last, row.checking)

    # aquarium:end block external-access

    def forget(self, before: float) -> None:
        """Removes the addresses whose last failure, wait and check lie before `before`."""
        from app.platform.models import SignInThrottle  # noqa: PLC0415 - the model needs Django set up

        old = SignInThrottle.objects.filter(last__lt=before, until__lt=before, checking__lt=before)
        retried(old.delete)
