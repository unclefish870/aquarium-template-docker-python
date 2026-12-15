"""Lists as CSV files to download (DAT-06, FMT-08): the format follows the language.

Every list of the catalog (`dir <object>`) exports with `export <object>`: all rows, with the same
filters. The columns are the fields of `--json`, a nested object's as `<field>.<inner>`, so that
they are the same in every language and stable for scripts. A language that writes a decimal
point, such as English, separates with commas; one that writes a decimal comma, such as German,
with semicolons, as spreadsheets of that language expect. Each language says its decimal mark in
its texts (`export.decimal_mark`), so a language a project adds brings its own. Always UTF-8 with
a byte order mark. A text that a spreadsheet would read as a formula is defused
(OWASP, CSV injection).
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# A text beginning with one of these is a formula in a spreadsheet (OWASP, CSV injection).
_FORMULA = ("=", "+", "-", "@", "\t", "\r")
# The purpose of `transfer` that sends a finished export.
EXPORT = "export"
# How long a file waits to be fetched again after a failed or missing download.
KEEP_MINUTES = 5


@dataclass(frozen=True, slots=True)
class Dialect:
    """How a CSV file is written for one language.

    Attributes:
        delimiter: Between two cells.
        decimal: In a number with a fraction.
    """

    delimiter: str
    decimal: str


DECIMAL_POINT = Dialect(delimiter=",", decimal=".")
DECIMAL_COMMA = Dialect(delimiter=";", decimal=",")


def dialect(decimal: str) -> Dialect:
    """The dialect of a language by its decimal mark: with a comma, semicolons between cells."""
    if decimal in {DECIMAL_POINT.decimal, DECIMAL_COMMA.decimal}:
        return DECIMAL_COMMA if decimal == DECIMAL_COMMA.decimal else DECIMAL_POINT
    return Dialect(delimiter=",", decimal=decimal)


def cell(value: object, dialect: Dialect) -> str:
    """One value as the text of its cell.

    `None` is empty; `True` and `False` are `true` and `false`; a number with a fraction takes
    the language's decimal mark; a list or an object is written as compact JSON; a text a
    spreadsheet would read as a formula gets a leading `'`.
    """
    match value:
        case None:
            return ""
        case bool():
            return "true" if value else "false"
        case int():
            return str(value)
        case float():
            return repr(value).replace(".", dialect.decimal)
        case str():
            return defused(value)
        case _:
            return defused(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def defused(text: str) -> str:
    """A text a spreadsheet shows as it is, never runs as a formula."""
    return f"'{text}" if text.startswith(_FORMULA) else text


def row(record: Mapping[str, object], columns: Sequence[str], dialect: Dialect) -> list[str]:
    """The cells of one record, by column; a column `a.b` reads `b` of the object `a`."""
    return [cell(_lookup(record, column), dialect) for column in columns]


def _lookup(record: Mapping[str, object], column: str) -> object:
    value: object = record
    for step in column.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(step)
    return value


@dataclass(frozen=True, slots=True)
class ExportReport:
    """What `export <object>` wrote, or would write in a dry run.

    Attributes:
        list: The object of the list, such as `job`.
        rows: The number of rows.
        file: The file's name, which downloads it through the purpose `export`; `None` in a dry
            run. It waits only for the account that exported it and is removed once it was sent
            whole, or `KEEP_MINUTES` after it was written or a download of it last began.
        size: Its size in bytes; 0 in a dry run.
    """

    list: str
    rows: int
    file: str | None
    size: int
