"""What Aquarium Core reads from the reference database (DAT-09, DAT-15).

Facts the program ships and never changes while it runs. Each caller has Django set up already;
the calls are rare (a page, a new schedule, the start), so nothing is kept in memory.
"""

from collections.abc import Mapping

from app.platform.orm import translated
from app.platform.routers import REFERENCE

# The models need Django set up, so they are imported inside the functions.
# ruff: noqa: PLC0415


def media_type(extension: str) -> str | None:
    """The media type of a file extension without its dot; `None` for an unknown one."""
    from app.platform.reference.models import MediaType

    with translated(REFERENCE):
        found = MediaType.objects.filter(extension=extension)
        return found.values_list("media_type", flat=True).first()


def schedule_forms() -> Mapping[str, str]:
    """The cron string of each short form of a schedule's time, such as `@daily`."""
    from app.platform.reference.models import ScheduleForm

    with translated(REFERENCE):
        return dict(ScheduleForm.objects.values_list("name", "cron"))


def sign_in_ways() -> Mapping[str, frozenset[str]]:
    """The ways to sign in each kind of service allows."""
    from app.platform.reference.models import SignInWay

    ways: dict[str, frozenset[str]] = {}
    with translated(REFERENCE):
        for service, way in SignInWay.objects.values_list("service", "auth"):
            ways[service] = ways.get(service, frozenset()) | {way}
    return ways


def color_pairs() -> tuple[tuple[str, str, float], ...]:
    """The colors on top of each other: the one in front, the one behind, the least contrast."""
    from app.platform.reference.models import ColorPair

    with translated(REFERENCE):
        return tuple(ColorPair.objects.values_list("front", "back", "minimum"))


# aquarium:begin block installable-app
def app_icons() -> tuple[tuple[str, str, str], ...]:
    """The icons of the web app manifest: file, sizes, purpose."""
    from app.platform.reference.models import AppIcon

    with translated(REFERENCE):
        return tuple(AppIcon.objects.values_list("file", "sizes", "purpose"))


def app_shortcuts() -> tuple[tuple[str, str], ...]:
    """The shortcuts of the web app manifest: the text key of the title, and the address."""
    from app.platform.reference.models import AppShortcut

    with translated(REFERENCE):
        return tuple(AppShortcut.objects.values_list("title", "path"))


# aquarium:end block installable-app
