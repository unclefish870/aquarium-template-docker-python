"""The models of the reference database (DAT-09); the CSV seed of each table fills it."""

from django.db import models

from app.platform.constraints import between


class MediaType(models.Model):
    """File extensions, without the dot, and their media types.

    The answer of an MCP tool names the type of an exported file from it (entrypoints/mcp).
    """

    extension: models.TextField[str, str] = models.TextField(primary_key=True)
    media_type: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does."""

        db_table = "media_type"
        ordering = ("extension",)


class ScheduleForm(models.Model):
    """The short forms of a schedule's time, such as `@daily`, and the cron string of each."""

    name: models.TextField[str, str] = models.TextField(primary_key=True)
    cron: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does."""

        db_table = "schedule_form"
        ordering = ("name",)


class SignInWay(models.Model):
    """The ways to sign in each kind of service allows (UI-20): `sftp` a password or a key."""

    pk = models.CompositePrimaryKey("service", "auth")
    service: models.TextField[str, str] = models.TextField()
    auth: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does."""

        db_table = "sign_in_way"
        ordering = ("service", "auth")


class ColorPair(models.Model):
    """The colors the interface puts on top of each other, with their least contrast (UI-14).

    4.5:1 for text, 3:1 for the borders of controls, the focus ring, icons and the palette in
    charts (WCAG 2.2, 1.4.3 and 1.4.11). An avatar writes its initials in the accent's text color
    on a palette color. The sidebar has its own text, muted text, active view and focus ring on
    its own background; the bar carries text, controls and the focus ring of the page.
    """

    position: models.IntegerField[int, int] = models.IntegerField(primary_key=True)
    front: models.TextField[str, str] = models.TextField()
    back: models.TextField[str, str] = models.TextField()
    minimum: models.FloatField[float, float] = models.FloatField()

    class Meta:
        """The table keeps its name, as its seed does; the workbench shows this order."""

        db_table = "color_pair"
        ordering = ("position",)
        constraints = (between("color_pair", "minimum", 1, 21),)  # WCAG's range of a contrast


# aquarium:begin block installable-app
class AppIcon(models.Model):
    """The icons of the web app manifest: file, size, purpose.

    A maskable icon keeps its picture in the inner 80%, the platform cuts the rest to its shape;
    icon.svg is drawn so that one picture serves both.
    """

    position: models.IntegerField[int, int] = models.IntegerField(primary_key=True)
    file: models.TextField[str, str] = models.TextField(unique=True)
    sizes: models.TextField[str, str] = models.TextField()
    purpose: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does; the manifest has this order."""

        db_table = "app_icon"
        ordering = ("position",)


class AppShortcut(models.Model):
    """The shortcuts in the installed app's menu: the key of the title and the view.

    Views every account may open: the manifest is the same for every account, so no view of the
    administration. Platforms show about four.
    """

    position: models.IntegerField[int, int] = models.IntegerField(primary_key=True)
    title: models.TextField[str, str] = models.TextField()
    path: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table keeps its name, as its seed does; the manifest has this order."""

        db_table = "app_shortcut"
        ordering = ("position",)


# aquarium:end block installable-app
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
