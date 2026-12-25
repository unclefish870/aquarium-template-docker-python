---
name: aquarium-external-access
description: "Block \"access from outside\": how catalog commands face other programs and AI agents (HTTP API /api/v1/ with bearer token, MCP tool) and the flags deciding it; personal tokens, OAuth clients, MCP connections with roles, expiry, revocation; MCP over stdio and on port 8081 with OAuth and consent; people-only mcp.* settings; the /mcp proxy; connecting AI clients (docs/mcp.md); no breaking API change in v1; API page; tests. Use when: the block is kept and a command is added, changed, renamed or removed; a command must stay inside; a script, service or AI agent should reach it; an access, token, consent or OAuth sign-in is in question; MCP or the API fails from outside (401, 403, 429, missing tool); docs/mcp.md or the /mcp proxy rules change; the API document changed after 1.0.0. Not for: restoring the block (aquarium-architecture); the catalog entry, the web app's API, outgoing calls and webhooks (aquarium-backend); sign-in, roles, secrets in general (aquarium-security); versions, changelog (aquarium-release)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-external-access

How other programs and AI agents reach the program from outside, and what the agent does so that they reach exactly
what they should. Three things matter most:

1. **Nothing outside is written by hand.** Every catalog command already is an endpoint below `/api/v1/` and an MCP
   tool `<verb>_<object>` (UI-18, MCP-01). The agent's work is the catalog entry: its level, its flags and its texts
   decide what a script or an agent may call, what the client asks before a call, and what never leaves the inside.
   There is no tool, route, serializer or schema to write.
2. **The least power, always revocable.** An access holds one role, never `admin`, within its user's role at every
   call; a local MCP server starts with `read`; the settings that let clients in are changed by people only. The agent
   never creates a token for a user, never writes one into a file, a test, a commit or the chat, and never widens the
   door to make a call pass.
3. **The outside relies on names.** A command's name is its API address and its tool name. From `1.0.0` on the API
   promises no breaking change inside `v1`, and the fast gate holds it (`scripts/api_stability.py`): a rename, a
   removed command or a new required argument waits for `/api/v2/`, so it is avoided.

This skill belongs to the Aquarium skill pack and exists only with the block `external-access`: pruning the block
removes this folder with it. `aquarium-main` comes first: precedence, the binding rules summary and the map of all
skills are there. The catalog entry and the API in general are in `aquarium-backend`; roles, sign-in and secrets in
`aquarium-security`.

## 1. When a task touches the outside

| The situation | What to do | Section |
| --- | --- | --- |
| a command is added or changed | set its outside face in the catalog; generate; check the tool list and the API document | §3, [guide-commands.md](references/guide-commands.md) |
| a command must never be run by a script or an agent | `inside_only=True` with the block's line marker | §3, [guide-commands.md](references/guide-commands.md) |
| a command is renamed or removed, an argument becomes required, a result field goes | breaking for scripts and agents; keep it compatible, or after 1.0.0 it waits for `/api/v2/` | §6, [guide-commands.md](references/guide-commands.md) |
| the user wants a script, n8n or another service to call the program | an access of the fitting kind and the least role; the user creates it | §4, [guide-accesses.md](references/guide-accesses.md) |
| the user wants an AI agent to use the program | local first (stdio, profile `read`); over the network only when the agent runs elsewhere | §5, [guide-mcp.md](references/guide-mcp.md) |
| a client must sign in by OAuth, the consent page, `mcp.client_ids`, `mcp.open_registration` | explain; an administrator decides and sets it | §4, [guide-accesses.md](references/guide-accesses.md) |
| `401`, `403`, `429`, a missing tool, `access_refused`, `access_without_https` | the troubleshooting table | [guide-mcp.md](references/guide-mcp.md) §6 |
| the reverse proxy, `web.base_path`, port 8081 | the proxy rules of `docs/installation.md` | [guide-mcp.md](references/guide-mcp.md) §4 |
| a release, a new client, a changed client configuration | `docs/mcp.md` per client (MCP-06) | [guide-mcp.md](references/guide-mcp.md) §5 |
| the page "API" (Swagger UI) | its three exceptions stay there; everything else applies | §7 |

## 2. What the block brings

| Part | Where | The agent |
| --- | --- | --- |
| the second door of the API: `Authorization: Bearer` below `/api/v1/` and for `/api/openapi.json` | `src/app/entrypoints/web/outside/door.py`, `django-oauth-toolkit` | uses it; never adds an address to it |
| three kinds of access: personal access token, OAuth client (client credentials), MCP connection | `src/app/modules/accounts/` (`accesses.py`, `domain/access.py`, `manage_accesses.py`) | `new access`, `dir access`, `del access`, `export access` |
| MCP locally: `myprog mcp --profile read\|operate\|admin` over standard input and output | `src/app/entrypoints/mcp/` | starts it for tests and for the user's client |
| MCP over the network: port 8081, `/mcp`, Streamable HTTP, stateless, JSON | `entrypoints/mcp/http.py`, MCP's Steward in `serve` | configures the proxy; never a second server |
| the OAuth sign-in of MCP clients, with the consent island | `entrypoints/web/outside/consent.py`, `clients.py`, `frontend/src/outside/ConsentIsland.vue` | leaves the flow as it is |
| the pages "Accesses" (profile and administration) | `frontend/src/outside/` | extends them like any page (`aquarium-ui`) |
| the page "API" with Swagger UI, read-only in operation | `frontend/src/api-docs/` | keeps its exceptions there (§7) |
| the API promise from `1.0.0` on | `scripts/api_stability.py` with `oasdiff`, in the fast gate | keeps the API compatible |
| the documents | `docs/mcp.md`, the marked parts of `docs/api.md`, `docs/installation.md` and `docs/operations.md` | keeps them current |

The block is asked in every planning (`external_access`, PLN-05; BLK-02). Removing it removes everything above, this
skill too; bringing it back later is `scripts/prune --restore external-access` (`aquarium-architecture`). Whatever the
block owns stands in its files or between its markers (`# aquarium:block external-access` on a line, `begin`/`end`
around several), so that the prune leaves nothing behind (QUA-13).

## 3. The outside face of a command

The catalog entry decides everything; the agent sets it in the same step as the command (`aquarium-backend`):

| Catalog | API with a bearer token | MCP tool |
| --- | --- | --- |
| `level` (`read`, `operate`, `admin`) | the access's role and its user's role both grant it, now; never `admin` | locally the profile; over the network the access's role |
| `changes_data`, `deletes_data` | `POST`, `del` `DELETE`; in the audit with user and access | `readOnlyHint` false; `destructiveHint` for `deletes_data` |
| `idempotent` | — | `idempotentHint`: calling again changes nothing more |
| `open_world` | — | `openWorldHint`: it reaches a tool, a file outside `/config` or the network |
| `confirm`, `confirm_target`, `dry_run` | `dry_run`, then `confirm: true` | without `yes: true` only the preview |
| `queued` | `202` and the job's address | the job's number; `type_job` at most every 10 s |
| `exports` | the download of its file | the file in the result up to 5 MB |
| `calls_per_minute` | per user and in addition per access | the same count |
| `reauthenticate` | refused to a token | never a tool |
| a `SECRET` argument | only in the body of a `POST` | never a tool |
| `inside_only` | `403` to a token | never a tool |
| `session` (`serve`, `shell`, `manage`, `mcp`) | no endpoint | never a tool |
| a command that changes schedules (`new`, `edit`, `hold`, `unhold`, `del schedule`) | as its level | only with `mcp.schedule_changes` on; `dir schedule` always |

**Inside only** is for what a script or an agent must never do whatever its role: managing accesses, the connections
to other services and their secrets, anything that would let a leaked token give itself more. A sign-in-related
command takes `reauthenticate` instead (SEC-09), which keeps it from the outside as well. The flag stands with
`# aquarium:block external-access` at the end of its line, since the field is the block's.

**After every catalog change:** `scripts/dev scripts/generate_docs.py`, then read the diff of `docs/openapi.json`
(`x-aquarium.outside`, the `security` of the operation) and run the MCP and outside tests (§8). The tool's description
is the command's English summary and description: write them for an agent that knows nothing else (CLI-11). The flags
with examples, the checklist and the tests: [guide-commands.md](references/guide-commands.md).

## 4. Accesses

| Kind | For | Made by | Its secret |
| --- | --- | --- | --- |
| personal access token | a script, `curl`, a home automation, a client with a fixed header | the user: `new access <name> --role read`, or the page "Accesses" | one token, shown once |
| OAuth client | a service that speaks OAuth (n8n): client credentials at `POST /o/token/` | the user: `new access <name> --role operate --kind client` | client ID and secret, shown once; tokens last an hour |
| MCP connection | an MCP client over the network that signs its user in (OAuth 2.1, PKCE) | the user, by allowing the client on the consent page | none to copy; tokens last an hour and renew |

- **Role:** `read`, `operate` or a custom role within the user's; never `admin`. A call runs what the access's role and
  its user's role both grant at that moment. Choose the least role that does the job, and one access per program, so
  that one can be revoked alone.
- **Expiry:** 90 days preselected; `--days <n>` or `--never`, which every list then shows.
- **Shown once, stored as a hash** (SEC-09): a lost token means a new access, never a lookup.
- **Revoking:** `del access <name>` (dry run first); it ends the token, the client's tokens and a connection's
  renewals at once. A role or an expiry is changed by revoking and creating anew.
- **Who:** every user manages their own; administrators list and revoke every user's; nobody creates one for another
  user, only the terminal for a user it names. Through a token or MCP no access is ever managed.

A token issued for one of the two doors works only there (RFC 8707): a connection's tokens count at `/mcp` alone; a
personal access token and a client's token, issued for no door, work at both. Talking with the user about accesses, the n8n setup and the settings for client sign-in:
[guide-accesses.md](references/guide-accesses.md).

## 5. MCP

| | Locally | Over the network |
| --- | --- | --- |
| when | the agent runs on the computer with the container (most cases) | the agent runs elsewhere: another computer, n8n, a cloud client |
| how | the client starts `docker exec -i <container> myprog mcp --profile read` | `https://<host>/mcp`, port 8081, behind a reverse proxy with HTTPS |
| sign-in | none: whoever may run `docker exec` is the terminal | a bearer token of an access, or the client's OAuth sign-in |
| power | the profile: `read` (default), `operate`, `admin` | the access's role within its user's, never `admin` |

- **Local first.** It needs no port, no proxy and no token. Recommend `read`, and more only for a named need.
- **Over the network** `serve` starts MCP's Steward on 8081 with a Granian behind it (`--interface asgi`); Django stays
  WSGI on 8080. `compose.yaml` has the line for 8081 commented out; the proxy sends `/mcp` to 8081 and the rest to
  8080, under one host name (MCP-05).
- **Calls are once and logged:** a changing call runs exactly once, even when its process ended in the middle; every
  call is the event `mcp_call`, a changing one is in the audit with the way `mcp` (MCP-04).
- **The settings only people change** (`change="person"`): `mcp.client_ids` (addresses of client metadata documents a
  client may use as its ID), `mcp.open_registration` (any client registers itself, at most 10 per address and hour),
  `mcp.schedule_changes` (agents may create, change and delete schedules). All off at first. The agent explains them
  and the administrator sets them; the third is decided in planning (`mcp_schedule_changes`, PLN-05).

The client configurations, the proxy, testing with a real client and troubleshooting:
[guide-mcp.md](references/guide-mcp.md).

## 6. Keeping the outside working

- **Names are the contract.** The command's name is the address `/api/v1/<verb>/<object>` and the tool
  `<verb>_<object>`; its arguments, `--json` fields and exit codes are what scripts and agents parse. A rename has no
  alias (CLI-08); it is breaking for both doors.
- **Compatible:** a new command, a new optional argument with a default that keeps the behavior, a new field in a
  result, a new choice that changes nothing old. **Breaking:** a removed or renamed command, argument or field, an
  argument made required, a narrower set of values, a changed meaning, a level raised (a role loses the command).
- **From `1.0.0` on** the fast gate runs `scripts/api_stability.py` whenever `docs/openapi.json` changed: oasdiff
  compares it with the newest tag `vX.Y.Z` from `v1.0.0`, an error fails; only a new field in an answer passes. In 0.x nothing is compared yet, but the
  users' scripts break all the same: say so in the changelog (`aquarium-release`).
- **A breaking change that cannot be avoided** after 1.0.0: a new command beside the old one, the old one kept and
  marked in its description until a MAJOR version; never a quiet change inside `v1`, never a gate switched off.

How to find what changed and how to keep it compatible: [guide-commands.md](references/guide-commands.md) §5.

## 7. The page "API"

The administration's page "API" embeds Swagger UI in one wrapper (`ApiView.vue`, `ApiReference.vue`) and reads
`/api/openapi.json`; "Try it out" is on only in development mode. Three exceptions hold there and nowhere else: Swagger
UI brings React and its own DOM; its labels stay English with a short note in the UI languages; its look comes from
`swagger.scss`, which maps its classes to the tokens of `ui.json` in light and dark (UI-18). Everything else applies:
administrators only, the CSP unchanged, its workbench section, keyboard operation, the contrast measurement. No second
Swagger route, no ReDoc, no Swagger for another document.

## 8. Commands and checks

| Command | Does |
| --- | --- |
| `scripts/dev scripts/generate_docs.py` | `docs/openapi.json`, `docs/cli.md`, the browser's client after a catalog change |
| `scripts/dev pytest tests/unit/entrypoints/mcp` | the tool list, schemas, annotations and profiles without a server |
| `scripts/dev pytest tests/integration/test_mcp_program.py` | the tools through the wired program, and `myprog mcp` over stdio |
| `scripts/dev pytest tests/integration/test_mcp_http.py tests/integration/test_mcp_consent.py` | MCP over the network, the door, the OAuth sign-in and consent |
| `scripts/dev pytest tests/integration/test_outside_access_program.py tests/integration/test_outside_accesses_program.py` | the API with a token, the roles, the accesses |
| `scripts/dev pytest tests/integration/test_outside_api_schema.py` | Schemathesis against every open operation with an access's token |
| `scripts/dev python3 scripts/api_stability.py` | the API against the last stable version (from `1.0.0` on) |
| `scripts/dev myprog dir access --json` | the accesses and the roles one may give (`offer.roles`) |

Which of them a change needs and how to write a test for a new command: [guide-commands.md](references/guide-commands.md)
§4.

## 9. Rules of this area

| Rule | In one sentence |
| --- | --- |
| MCP-01 | `myprog mcp`; every catalog command a tool, none written by hand; confirmation, jobs and exports kept |
| MCP-02 | Profiles locally, the access's role over the network; never secrets, `reauthenticate` or accesses; schedules only with the setting |
| MCP-03 | The annotations come from the catalog: read-only, destructive, idempotent, open world |
| MCP-04 | Every call logged as `mcp_call`; a changing one in the audit with user and access |
| MCP-05 | stdio locally; Streamable HTTP on 8081 over the network, with the program's own door and OAuth |
| MCP-06 | `docs/mcp.md` with a ready configuration per AI client, kept current with each release |

All in [rules-mcp.md](references/rules-mcp.md). Close by: UI-18 (the API and the access from outside), UI-19
(downloads), CLI-07, CLI-08, CLI-11, DAT-16 (in `aquarium-backend`); SEC-07, SEC-08, SEC-09 (in `aquarium-security`);
BLK-02, BLK-05, QUA-13 (in `aquarium-architecture`, `aquarium-testing`); PLN-05 (in `aquarium-planning`); FMT-07 (in
`aquarium-data`); LOG-06, LOG-14, CTR-15 (in `aquarium-operations`); REL-08 (in `aquarium-release`).

## 10. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `@mcp.tool()`, FastMCP or `MCPServer` with a hand-written tool | the catalog entry; the tool follows (MCP-01) |
| the SDK's own runner, `uvicorn`, `mcp.run(transport=…)` | Granian behind MCP's Steward started by `serve`; `import uvicorn` fails a test |
| the SSE transport, a session and a stream per client | Streamable HTTP, stateless, JSON answers |
| an API key table, `djangorestframework-api-key`, JWTs | the accesses of `django-oauth-toolkit`: hashed, expiring, revocable |
| DRF or Ninja views "for the external API" | the same catalog API below `/api/v1/` with a second door |
| a scope `admin` "for the automation", one token for everything | one access per program, the least role, never `admin` |
| CORS so that another site's browser can call the API | none; a service calls from its server (STK-07) |
| the bearer token accepted on every address | only below `/api/v1/` and for the OpenAPI document |
| tool calls that wait for a long command to end | the job's number at once; `type_job` |
| the client's approval prompt as the protection | profiles, roles, `inside_only`, `yes` and the annotations |
| "the user wants it, so turn on open registration" | the administrator decides, and turns it off again after the sign-in |
| a token pasted into `.mcp.json`, a test or the chat | an environment variable, the user's secret store; in tests `tests/support/mcp_client.py` |
| renaming a command "since it is clearer" | a breaking change for every script and agent (§6) |
| `/api/v2/` for one changed field | keep it compatible: a new optional argument or a new command |

## 11. Never

- A tool, an endpoint, a schema or a route for the outside written by hand.
- An access with `admin`, a widened door (a token on a page, on the confirmation, on an upload), a second sign-in, CORS.
- A command that manages accesses, connections or secrets without `inside_only`, or a sign-in-related one without
  `reauthenticate`.
- A token, a client secret or a connection's secret in a file, a log line, a test, a commit or the chat; an access
  created by the agent in a user's running program.
- `mcp.client_ids`, `mcp.open_registration` or `mcp.schedule_changes` changed by the agent.
- A breaking change inside `/api/v1/` after `1.0.0`, or `scripts/api_stability.py` skipped or weakened.
- Port 8081 published to the internet without the reverse proxy and HTTPS.
- Swagger UI's exceptions used anywhere else.

## 12. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-commands.md](references/guide-commands.md) | a command is added, changed or removed with the block kept; `inside_only`; compatibility; the tests of a command's outside face |
| [references/guide-accesses.md](references/guide-accesses.md) | a user wants a script, a service or an agent connected; tokens, clients, connections, roles, expiry; the settings for client sign-in |
| [references/guide-mcp.md](references/guide-mcp.md) | connecting an AI client locally or over the network; the proxy; `docs/mcp.md`; testing with a real client; troubleshooting |
| [references/rules-mcp.md](references/rules-mcp.md) | the binding rules of the MCP server (MCP) |
