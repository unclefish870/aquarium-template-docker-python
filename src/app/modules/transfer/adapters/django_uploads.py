"""Adapter: what is known of each upload beside its bytes, in the table `upload` (DAT-05)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from app.modules.transfer.domain.uploads import Upload
from app.platform.orm import retried, translated

# Django is imported inside the functions, once `ready` set it up (see django_accounts.py).
# ruff: noqa: PLC0415


@dataclass(frozen=True, slots=True)
class UploadRecord:
    """A row of the table.

    Attributes:
        upload: What was announced.
        result: The purpose's answer; `None` while the upload is not finished.
        changed: When it was announced or finished, whichever came last.
    """

    upload: Upload
    result: Mapping[str, str] | None
    changed: datetime


class DjangoUploadRecords:
    """The table `upload`.

    Args:
        ready: Sets Django up, once per process.
    """

    def __init__(self, ready: Callable[[], None]) -> None:
        self._ready = ready

    def add(self, record: UploadRecord) -> None:
        """Stores a new upload; one whose ID is there already stays as it is."""
        self._ready()
        from app.modules.transfer.adapters.models import Upload as Row

        upload = record.upload
        row = Row(
            id=upload.id,
            purpose=upload.purpose,
            name=upload.name,
            length=upload.length,
            owner=upload.owner,
            created=upload.created,
            result=None if record.result is None else dict(record.result),
            changed=record.changed,
        )
        with translated():
            retried(lambda: Row.objects.bulk_create([row], ignore_conflicts=True))

    def get(self, upload_id: str) -> UploadRecord | None:
        """The record of an upload, `None` without one."""
        self._ready()
        from app.modules.transfer.adapters.models import Upload as Row

        with translated():
            row = Row.objects.filter(id=upload_id).first()
        if row is None:
            return None
        upload = Upload(row.id, row.purpose, row.name, row.length, row.owner, row.created)
        return UploadRecord(upload, row.result, row.changed)

    def finish(self, upload_id: str, result: Mapping[str, str], now: datetime) -> None:
        """Keeps the purpose's answer."""
        self._ready()
        from app.modules.transfer.adapters.models import Upload as Row

        found = Row.objects.filter(id=upload_id)
        with translated():
            retried(lambda: found.update(result=dict(result), changed=now))

    def remove(self, upload_id: str) -> None:
        """Forgets an upload; one that is not there is fine."""
        self._ready()
        from app.modules.transfer.adapters.models import Upload as Row

        with translated():
            retried(Row.objects.filter(id=upload_id).delete)

    def changed(self) -> dict[str, datetime]:
        """When each upload was announced or finished, by its ID."""
        self._ready()
        from app.modules.transfer.adapters.models import Upload as Row

        with translated():
            return dict(Row.objects.values_list("id", "changed"))
