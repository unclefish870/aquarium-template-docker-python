"""Writes the browser's side of the API from the OpenAPI document (UI-18, UI-08).

One TypeScript file, frontend/src/api/generated.ts: the result types, a Zod schema of every call's
input (the forms check what the server checks), one function per endpoint over api/http.ts, the
query keys of Pinia Colada for the reading calls, and what the catalog says of each command that
the interface must know before calling it (confirmation, password, version). The document itself
comes from the catalog (app.entrypoints.web.openapi), so the browser and the server cannot drift
apart; generate_docs.py writes the file and checks it in the fast gate.
"""

import re
from collections.abc import Mapping
from typing import Any

# Any (QUA-02): an OpenAPI document nests freely.
type Schema = Mapping[str, Any]

TARGET = "frontend/src/api/generated.ts"
# Words a function may not be named; an operation of that name gets `Call` added. Written as
# text, which reads better than a list of 45 strings.
_RESERVED = frozenset(
    "break case catch class const continue debugger default delete do else enum export "  # noqa: SIM905 - the reserved words, readable as one line
    "extends false finally for function if import in instanceof new null return super switch "
    "this throw true try typeof var void while with yield let static implements interface "
    "package private protected public await".split()
)
_METHODS = ("get", "post", "delete")
_REF = "#/components/schemas/"
_PATH_PARAMETER = re.compile(r"\{(\w+)\}")


def render(document: Schema, program: str) -> str:
    """Returns the content of frontend/src/api/generated.ts.

    Args:
        document: The OpenAPI document of the program.
        program: The program's name, which names its CSRF cookie.

    Returns:
        The TypeScript source.
    """
    lines = [
        "// Generated from the OpenAPI document of the command catalog by scripts/generate_docs.py",
        "// (UI-18); do not edit. Every call goes through api/http.ts.",
        'import { z } from "zod";',
        'import { type CallOptions, client } from "./http";',
        "",
        "// Zod would try `new Function` for speed, which the CSP refuses and reports (SEC-08).",
        "z.config({ jitless: true });",
        "",
        f"export const CSRF_COOKIE = {_text(f'{program}_csrf')};",
        "",
        "const api = client(CSRF_COOKIE);",
        "",
        "// --- Results ------------------------------------------------------------------------",
    ]
    for name, schema in document["components"]["schemas"].items():
        lines += ["", f"export type {name} = {_type(schema, 0)};"]
    operations = list(_operations(document))
    lines += [
        "",
        "// --- Inputs, checked as the server checks them ----------------------------------",
    ]
    for operation in operations:
        if operation.fields:
            lines += ["", *_input(operation)]
    lines += [
        "",
        "// --- Calls ---------------------------------------------------------------------",
    ]
    for operation in operations:
        lines += ["", *_call(operation)]
    lines += [
        "",
        "// --- Query keys of Pinia Colada, for the reading calls ----------------------------",
        "",
        "export const keys = {",
    ]
    for operation in operations:
        if operation.method == "get":
            lines += _key(operation)
    lines += [
        "} as const;",
        "",
        "// --- What the catalog says of each command, for the interface -----------------------",
        "",
        "export interface CommandInfo {",
        "  /** The command's name, as the CLI writes it. */",
        "  command: string;",
        '  level: "read" | "operate" | "admin";',
        "  /** Who may run it (UI-04): its role, every account for itself, or `admin`. */",
        '  grant: "role" | "own" | "manage";',
        "  /** Changing or deleting: the interface shows the dry run first (UI-07). */",
        "  confirm: boolean;",
        "  /** Runs only after a fresh confirmation of the signed-in user's password (SEC-09). */",
        "  reauthenticate: boolean;",
        "  /** Sends `If-Match` with the version of the record (UI-08). */",
        "  versioned: boolean;",
        "  /** Runs as a job; the answer is `202` with its number. */",
        "  queued: boolean;",
        "  /** A schedule may run it (DAT-16). */",
        "  schedulable: boolean;",
        "  /** Its options as a command line writes them, with the values of a choice. */",
        "  options: readonly { name: string; choices: readonly string[] }[];",
        "}",
        "",
        "export const commands = {",
    ]
    for operation in operations:
        lines += _command(operation)
    lines += ["} as const satisfies Record<string, CommandInfo>;", ""]
    return "\n".join(lines)


class _Operation:
    """One method of one path, with what the generator needs of it."""

    def __init__(self, path: str, method: str, spec: Schema) -> None:
        self.path = path
        self.method = method
        self.spec = spec
        self.id: str = spec["operationId"]
        self.function = _function_name(self.id)
        self.fields = _fields(spec)

    @property
    def input_name(self) -> str:
        return self.function[:1].upper() + self.function[1:] + "Input"

    @property
    def schema_name(self) -> str:
        return self.function + "Input"

    @property
    def needs_input(self) -> bool:
        return any(required for _, _, required in self.fields)


def _operations(document: Schema) -> list[_Operation]:
    return [
        _Operation(path, method, item[method])
        for path, item in document["paths"].items()
        for method in _METHODS
        # A call that is no JSON, such as an upload in pieces or a download, has no function.
        if method in item and item[method].get("x-aquarium-client", True)
    ]


def _fields(spec: Schema) -> list[tuple[str, Schema, bool]]:
    """Name, schema and whether it is required, of every parameter and body property."""
    fields = [
        (p["name"], p["schema"], bool(p.get("required")))
        for p in spec.get("parameters", [])
        if p["in"] in {"path", "query"}
    ]
    body = spec.get("requestBody", {}).get("content", {}).get("application/json", {})
    if body:
        schema = body["schema"]
        required = set(schema.get("required", []))
        fields += [(name, s, name in required) for name, s in schema["properties"].items()]
    return fields


def _input(operation: _Operation) -> list[str]:
    lines = [f"export const {operation.schema_name} = z.object({{"]
    lines += [
        f"  {_key_name(name)}: {_zod(schema, required)},"
        for name, schema, required in operation.fields
    ]
    lines += [
        "});",
        f"export type {operation.input_name} = z.infer<typeof {operation.schema_name}>;",
    ]
    return lines


def _call(operation: _Operation) -> list[str]:
    result = _result(operation.spec)
    method = operation.method.upper()
    summary = operation.spec.get("summary", "")
    command = operation.spec.get("x-aquarium", {}).get("command", operation.id)
    lines = [f"/** {summary} (`{command}`) */"]
    if not operation.fields:
        lines += [
            f"export function {operation.function}(options?: CallOptions): Promise<{result}> {{",
            f"  return api.call({_text(method)}, {_text(operation.path)}, {{}}, options);",
            "}",
        ]
        return lines
    default = "" if operation.needs_input else " = {}"
    lines += [
        f"export function {operation.function}(",
        f"  input: {operation.input_name}{default},",
        "  options?: CallOptions,",
        f"): Promise<{result}> {{",
    ]
    names = _PATH_PARAMETER.findall(operation.path)
    if not names:
        lines.append(
            f"  return api.call({_text(method)}, {_text(operation.path)}, input, options);"
        )
    else:
        address = _PATH_PARAMETER.sub(
            lambda m: f"${{encodeURIComponent(String({m.group(1)}))}}", operation.path
        )
        lines += [
            f"  const {{ {', '.join(names)}, ...query }} = input;",
            f"  return api.call({_text(method)}, `{address}`, query, options);",
        ]
    return [*lines, "}"]


def _key(operation: _Operation) -> list[str]:
    if not operation.fields:
        return [f'  {operation.function}: () => ["api", {_text(operation.id)}] as const,']
    default = "" if operation.needs_input else " = {}"
    return [
        f"  {operation.function}: (input: {operation.input_name}{default}) =>",
        f'    ["api", {_text(operation.id)}, input] as const,',
    ]


def _command(operation: _Operation) -> list[str]:
    info = operation.spec.get("x-aquarium")
    if info is None or "command" not in info:
        return []  # no command: events, texts, the session
    fields = {
        "command": _text(info["command"]),
        "level": _text(info["level"]),
        "grant": _text(info["grant"]),
        "confirm": _literal(bool(info["confirm"])),
        "reauthenticate": _literal(bool(info["reauthenticate"])),
        "versioned": _literal(bool(info["versioned"])),
        "queued": _literal(bool(info["queued"])),
        "schedulable": _literal(bool(info["schedulable"])),
        "options": _options(info["options"]),
    }
    return [
        f"  {operation.function}: {{",
        *(f"    {name}: {value}," for name, value in fields.items()),
        "  },",
    ]


def _options(options: list[Schema]) -> str:
    """The options of a command as a TypeScript array, on one line."""
    parts = []
    for option in options:
        choices = ", ".join(_text(str(choice)) for choice in option["choices"])
        parts.append(f"{{ name: {_text(str(option['name']))}, choices: [{choices}] }}")
    return f"[{', '.join(parts)}]"


def _result(spec: Schema) -> str:
    """The answer's type: the result, or the job of a long-running command (202), or both."""
    found = []
    for status in ("200", "202"):
        answer = spec["responses"].get(status, {})
        schema = answer.get("content", {}).get("application/json", {}).get("schema")
        if schema is not None:
            found.append(_type(schema, 0))
    return " | ".join(found) or "void"


def _type(schema: Schema, depth: int) -> str:  # noqa: PLR0911 - one return per JSON type
    if not {"$ref", "anyOf", "enum", "type"} & set(schema):
        return "unknown"  # any JSON, for example a job's result
    if "$ref" in schema:
        return str(schema["$ref"]).removeprefix(_REF)
    if "anyOf" in schema:  # int and float are both `number`: each part once
        return " | ".join(dict.fromkeys(_type(part, depth) for part in schema["anyOf"]))
    if "enum" in schema:
        return " | ".join(_literal(value) for value in schema["enum"])
    kind = schema.get("type")
    if isinstance(kind, list):
        return " | ".join(_type({**schema, "type": part}, depth) for part in kind)
    if kind == "array":
        items: Schema = schema["items"]
        union = (
            "anyOf" in items
            or len(items.get("enum", ())) > 1
            or isinstance(items.get("type"), list)
        )
        item = _type(items, depth)
        return f"({item})[]" if union else f"{item}[]"
    if kind == "object":
        return _object(schema, depth)
    scalars = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean"}
    return scalars.get(str(kind), "null")


def _object(schema: Schema, depth: int) -> str:
    properties: Schema = schema.get("properties", {})
    extra = schema.get("additionalProperties")
    if not properties:
        value = _type(extra, depth) if isinstance(extra, Mapping) else "unknown"
        return f"Record<string, {value}>"
    required = set(schema.get("required", []))
    inner = "  " * (depth + 1)
    lines = [
        f"{inner}{_key_name(name)}{'' if name in required else '?'}: {_type(s, depth + 1)};"
        for name, s in properties.items()
    ]
    return "{\n" + "\n".join(lines) + "\n" + "  " * depth + "}"


def _zod(schema: Schema, required: bool) -> str:
    value = _zod_value(schema)
    return value if required else value + ".optional()"


def _zod_value(schema: Schema) -> str:
    kind = schema.get("type")
    if "enum" in schema:
        value = f"z.enum([{', '.join(_literal(v) for v in schema['enum'])}])"
    elif kind in {"integer", "number"}:
        value = _zod_number(schema)
    elif kind == "boolean":
        value = "z.boolean()"
    elif kind == "array":  # a body of records, for example the web vitals
        value = f"z.array({_zod_value(schema['items'])})"
        if "maxItems" in schema:
            value += f".max({schema['maxItems']})"
    elif kind == "object":
        value = _zod_object(schema)
    else:
        value = "z.string()"
        if schema.get("format") == "password":
            value += ".min(1)"  # a secret is never empty (SEC-09)
    return value


def _zod_number(schema: Schema) -> str:
    value = "z.number().int()" if schema.get("type") == "integer" else "z.number()"
    if "minimum" in schema:
        value += f".min({schema['minimum']})"
    if "maximum" in schema:
        value += f".max({schema['maximum']})"
    return value


def _zod_object(schema: Schema) -> str:
    required = set(schema.get("required", []))
    fields = ", ".join(
        f"{_key_name(name)}: {_zod(s, name in required)}"
        for name, s in schema.get("properties", {}).items()
    )
    value = f"z.object({{ {fields} }})"
    return value + ".strict()" if schema.get("additionalProperties") is False else value


def _function_name(operation_id: str) -> str:
    first, *rest = re.split(r"[_\-]", operation_id)
    name = first + "".join(word[:1].upper() + word[1:] for word in rest)
    return name + "Call" if name in _RESERVED else name


def _key_name(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_$][\w$]*", name) else _text(name)


def _literal(value: object) -> str:
    if isinstance(value, str):
        return _text(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    return "null" if value is None else str(value)


def _text(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
