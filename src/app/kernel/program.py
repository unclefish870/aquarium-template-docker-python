"""Facts about the running program, for --version, `status` and the `run_started` event."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Standards:
    """The Aquarium template the program is built with, from `[standards]` of targets.toml (REL-12).

    Attributes:
        version: The template version, for example `1.0.0`.
        repository: Where the template lives, the link of "Built with Aquarium" (LIC-01).
        license: The template's license, an SPDX identifier.
        copyright: Its copyright line.
        variant: The variant of the family the program is made from, for example `reef`; empty in
            the template itself and in a project from before the variants.
    """

    version: str = ""
    repository: str = ""
    license: str = ""
    copyright: str = ""
    variant: str = ""

    @property
    def name(self) -> str:
        """The name of the variant with its family, for example `Aquarium Reef`."""
        return f"Aquarium {self.variant.capitalize()}".rstrip()


@dataclass(frozen=True, slots=True)
class ComponentNotice:
    """One shipped third-party component for the page "About" (LIC-01, LIC-05, DAT-07).

    Attributes:
        name: Component name.
        version: Installed or shipped version.
        ecosystem: Origin group (`aquarium`, `tool`, `native`, `vendored`, `python`, `cargo`,
            `npm`, `debian`).
        license: SPDX license expression.
        inclusion: How the component is shipped, in English (as in THIRD_PARTY_NOTICES.md).
        kind: The kind of inclusion as a text key for the page (`python`, `debian_base`, ...);
            empty when the reference data predates it.
        part_of: For a Rust crate or library compiled into a shipped binary, the binaries it is
            compiled into (`granian, pydantic-core`, `CPython (_ssl, _hashlib)`); empty otherwise.
        source: Upstream URL or source reference.
        notice: Attribution or NOTICE text, empty when none applies.
        texts: For a component compiled into a shipped binary, the ids of the license texts it
            ships with; each text is kept once for all components (`read_notice_texts`).
    """

    name: str
    version: str
    ecosystem: str
    license: str
    inclusion: str = ""
    kind: str = ""
    part_of: str = ""
    source: str = ""
    notice: str = ""
    texts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ProgramInfo:
    """Name and version from pyproject.toml (PRI-13), and the platform the program runs on.

    Attributes:
        name: The command name (SET-10).
        version: The program version.
        python: The Python version.
        architecture: The machine architecture, for example `x86_64` or `aarch64`.
        description: The one-line description, for `/llms.txt` (UI-17).
        repository: The repository's address, empty if the project has none.
        license: The program's license, an SPDX expression; empty if pyproject.toml names none.
        aquarium: The Aquarium template it is built with.
    """

    name: str
    version: str
    python: str
    architecture: str
    description: str = ""
    repository: str = ""
    license: str = ""
    aquarium: Standards = field(default_factory=Standards)

    def version_line(self, *, toned: bool = False) -> str:
        """The line of `--version`, for example `myprog 1.4.2 (Aquarium Reef 1.0.0, Python 3.14.8)`.

        Args:
            toned: In the Aquarium tone, which a person at a terminal gets under the banner:
                `myprog Version 1.4.2 (Aquarium Reef 1.0.0, Python 3.14.8)`.
        """
        built = f"{self.aquarium.name} {self.aquarium.version}, " if self.aquarium.version else ""
        word = f"{self.name} Version {self.version}" if toned else f"{self.name} {self.version}"
        return f"{word} ({built}Python {self.python})"
