"""The browser's API client written from the OpenAPI document (UI-18, UI-08)."""

# Any (QUA-02): an OpenAPI document nests freely.
from typing import Any

import client_code

RESULT: dict[str, Any] = {
    "type": "object",
    "properties": {
        "count": {"type": "integer"},
        "name": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "state": {"type": "string", "enum": ["on", "off"]},
        "tags": {"type": "array", "items": {"type": "string"}},
        "either": {"type": "array", "items": {"type": ["string", "null"]}},
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"a": {"type": "boolean"}},
                "required": ["a"],
            },
        },
        "extra": {"type": "object", "additionalProperties": {"type": "number"}},
    },
    "required": ["count", "name", "state", "tags", "either", "rows"],
}


def _document() -> dict[str, Any]:
    ok = {
        "200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Thing"}}}}
    }
    return {
        "components": {"schemas": {"Thing": RESULT}},
        "paths": {
            "/api/v1/dir/thing": {
                "get": {
                    "operationId": "dir_thing",
                    "summary": "list the things",
                    "x-aquarium": {
                        "command": "dir thing",
                        "level": "read",
                        "grant": "role",
                        "confirm": False,
                        "reauthenticate": False,
                        "versioned": False,
                        "queued": False,
                        "schedulable": False,
                        "options": [{"name": "--limit", "choices": []}],
                    },
                    "parameters": [
                        {
                            "name": "limit",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "integer", "minimum": 0, "maximum": 1000},
                        },
                        {"name": "If-Match", "in": "header", "schema": {"type": "string"}},
                    ],
                    "responses": ok,
                }
            },
            "/api/v1/new/thing": {
                "post": {
                    "operationId": "new_thing-kind",
                    "summary": "make a thing",
                    "x-aquarium": {
                        "command": "new thing-kind",
                        "level": "admin",
                        "grant": "manage",
                        "confirm": True,
                        "reauthenticate": True,
                        "versioned": True,
                        "queued": False,
                        "schedulable": True,
                        "options": [{"name": "--kind", "choices": ["a", "b"]}],
                    },
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "secret": {"type": "string", "format": "password"},
                                        "dry_run": {"type": "boolean"},
                                    },
                                    "required": ["name", "secret"],
                                }
                            }
                        }
                    },
                    "responses": {"204": {"description": "done"}},
                }
            },
            # No command; with the block `external-access` its `x-aquarium` says only `outside`.
            "/api/v1/import": {
                "get": {"operationId": "import", "responses": ok, "x-aquarium": {"outside": True}}
            },
        },
    }


def test_results_become_types_with_unions_optional_fields_and_records() -> None:
    code = client_code.render(_document(), "myprog")
    assert 'export const CSRF_COOKIE = "myprog_csrf";\n\nconst api = client(CSRF_COOKIE);' in code
    assert '  count: number;\n  name: string | null;\n  state: "on" | "off";' in code
    assert "  tags: string[];" in code
    assert "  either: (string | null)[];" in code
    assert "  rows: {\n    a: boolean;\n  }[];" in code
    assert "  extra?: Record<string, number>;" in code


def test_inputs_become_zod_schemas_as_the_server_checks_them() -> None:
    code = client_code.render(_document(), "myprog")
    assert "  limit: z.number().int().min(0).max(1000).optional()," in code
    assert (
        "  name: z.string(),\n  secret: z.string().min(1),\n  dry_run: z.boolean().optional(),"
        in code
    )
    assert "If-Match" not in code.split("--- Calls")[0]  # a header is no input


def test_each_endpoint_is_a_function_and_reading_ones_have_a_query_key() -> None:
    code = client_code.render(_document(), "myprog")
    assert "export function dirThing(\n  input: DirThingInput = {}," in code
    assert (
        '): Promise<Thing> {\n  return api.call("GET", "/api/v1/dir/thing", input, options);'
        in code
    )
    assert "export function newThingKind(\n  input: NewThingKindInput,\n" in code
    assert "): Promise<void> {" in code
    assert "/** list the things (`dir thing`) */" in code
    keys = code.split("export const keys = {")[1].split("export const commands")[0]
    assert (
        '  dirThing: (input: DirThingInput = {}) =>\n    ["api", "dir_thing", input] as const,'
        in keys
    )
    assert "newThingKind" not in keys


def test_a_reserved_word_gets_a_suffix() -> None:
    code = client_code.render(_document(), "myprog")
    assert "export function importCall(options?: CallOptions): Promise<Thing> {" in code


def test_each_command_carries_what_the_catalog_says_before_a_call() -> None:
    code = client_code.render(_document(), "myprog")
    commands = code[code.index("export const commands = {") :]
    assert (
        "  newThingKind: {\n"
        '    command: "new thing-kind",\n'
        '    level: "admin",\n'
        '    grant: "manage",\n'
        "    confirm: true,\n"
        "    reauthenticate: true,\n"
        "    versioned: true,\n"
        "    queued: false,\n"
        "    schedulable: true,\n"
        '    options: [{ name: "--kind", choices: ["a", "b"] }],\n'
        "  },"
    ) in commands
    assert "importCall:" not in commands  # no command: not in the catalog
    assert commands.rstrip().endswith("} as const satisfies Record<string, CommandInfo>;")
