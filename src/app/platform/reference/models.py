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
