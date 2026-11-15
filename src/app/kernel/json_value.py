"""The value of a JSON document: what `--json` writes and a queued job keeps as its result."""

type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None
