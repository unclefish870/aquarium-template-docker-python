"""One kind of data the program keeps for itself, as test_internal_stores.py lists it (DAT-17)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Store:
    """One kind of data the program keeps for itself, with what keeps it small.

    Attributes:
        name: What it is.
        tables: The tables it is, if it is a table.
        bounds: What limits it: `setting:<key>`, `constant:<module>:<name>` or
            `design:<test file>::<test>` for a size the design bounds, shown by that test.
        cleaners: What removes the rest, `<module>:<Class.method>` or `<module>:<function>`.
        called_in: The file in `src/app` that calls the clean-up.
        tested_by: The test file that calls it, where the tests name neither its class nor a
            fake of it.
    """

    name: str
    tables: tuple[str, ...]
    bounds: tuple[str, ...]
    cleaners: tuple[str, ...]
    called_in: str
    tested_by: str = ""
