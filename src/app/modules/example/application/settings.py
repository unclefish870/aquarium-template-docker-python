"""The settings of the example module (FMT-07): its section `example`, registered in bootstrap.py.

Users change them in the group `example` of config/settings/settings.xml, as `example.skip_hidden`
and `example.extensions`; a value only developers set would go to the section `example:` of
config/backend/app_config.yaml instead. A use case reads them through a callable, so that a change
applies without a restart.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True, slots=True)
class ExampleSettings:
    """What `run checksum` includes.

    Attributes:
        skip_hidden: Leave out files and folders whose names start with a dot.
        extensions: The file extensions to include, without the dot; empty includes all.
    """

    skip_hidden: bool
    extensions: tuple[str, ...]

    def includes(self, relative: PurePosixPath) -> bool:
        """Whether a file below the folder is included; extensions are compared ignoring case.

        Args:
            relative: The file's path below the folder.
        """
        if self.skip_hidden and any(part.startswith(".") for part in relative.parts):
            return False
        if not self.extensions:
            return True
        return relative.suffix[1:].casefold() in {e.casefold() for e in self.extensions}
