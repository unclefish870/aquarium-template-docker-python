"""The sign-in throttle's state in web.sqlite (SEC-09), through the Django ORM.

Django is imported only when the store is used, so that bootstrap.py can build the site without it.
Every change is one transaction; Django's connection starts it with `BEGIN IMMEDIATE`, so that
processes and threads change an address one after the other.
"""

from collections.abc import Callable

from app.entrypoints.web.protection import Failures


class DatabaseThrottleStore:
    """The table `web_signinthrottle`."""

    def change[T](
        self, address: str, change: Callable[[Failures | None], tuple[Failures | None, T]]
    ) -> T:
        """Reads, changes and stores the address's entry in one transaction."""
        from django.db import transaction  # noqa: PLC0415 - Django only once it is set up

        from app.entrypoints.web.models import SignInThrottle  # noqa: PLC0415

        with transaction.atomic():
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

    def forget(self, before: float) -> None:
        """Removes the addresses whose last failure, wait and check lie before `before`."""
        from app.entrypoints.web.models import SignInThrottle  # noqa: PLC0415

        SignInThrottle.objects.filter(
            last__lt=before, until__lt=before, checking__lt=before
        ).delete()
