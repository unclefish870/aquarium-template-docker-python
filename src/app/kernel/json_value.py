"""The value of a JSON document: what `--json` writes and a queued job keeps as its result."""

from dataclasses import dataclass

type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None


@dataclass(frozen=True)
class Grows:
    """Marks a set of values in an answer that a later version may add to (UI-18).

    `Annotated[Literal[...], GROWS]` or `Annotated[SomeEnum, GROWS]`: the API's schema states the
    values with `x-extensible-enum` too, so a new value is no breaking change inside `v1`, and a
    client reads a value it does not know yet as unknown, never as an error.
    """


GROWS = Grows()
