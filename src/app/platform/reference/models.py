"""The models of the reference database (DAT-09); the CSV seed of each table fills it."""

from django.db import models


class MediaType(models.Model):
    """Sample reference data of the template: file extensions and their media types.

    Replace it with the program's own reference data; the seed of the same name,
    reference/seed/media_type.csv, fills it.
    """

    extension: models.TextField[str, str] = models.TextField(primary_key=True)
    media_type: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does."""

        db_table = "media_type"
        ordering = ("extension",)


# aquarium:begin block example
class ApprovalMoveRow(models.Model):
    """The moves of the example's requests (DAT-15): from which state each move leads where.

    The seed reference/seed/approval_move.csv fills it; the store of the requests reads it. A
    move may leave from several states, each to a state of its own: the move and the state it
    leaves are the key.
    """

    pk = models.CompositePrimaryKey("move", "from_state")
    move: models.TextField[str, str] = models.TextField()
    from_state: models.TextField[str, str] = models.TextField()
    to_state: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does."""

        db_table = "approval_move"
        ordering = ("move", "from_state")


# aquarium:end block example
