r"""The names of new files and folders in an area (DAT-01).

A name the program creates must work on every file system a user may mount: the data volume is
often a share of a NAS that Windows, macOS and Linux reach. So a new name is checked for all of
them (pathvalidate's `universal` platform: no `/ \\ : * ? " < > |`, no control character, no
reserved name such as `con`, at most 255 bytes) and stored in the composed Unicode form (NFC), so
that the same name typed on macOS and on Linux is the same file. Existing names are read as they
are: a folder of the user may hold any name its file system allows.
"""

import unicodedata

from pathvalidate import ValidationError, validate_filename

from app.kernel.errors import PathNotAllowedError


def new_name(name: str) -> str:
    """The name to create, in NFC.

    Raises:
        PathNotAllowedError: `name_not_allowed`, with the reason.
    """
    composed = unicodedata.normalize("NFC", name)
    try:
        validate_filename(composed, platform="universal")
    except ValidationError as error:
        raise PathNotAllowedError("name_not_allowed", name=name, reason=error.reason.name) from None
    return composed
