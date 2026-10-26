# MCP server (MCP)

The MCP server makes the program usable by AI agents through the Model Context Protocol. It is part of the core
(BLK-01). Load this file whenever commands change.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## MCP-01 MCP server generated from the command catalog

**Rule.** `myprog mcp` starts the MCP server. Every catalog command (CLI-02) becomes one MCP tool named
`<verb>_<object>`, or `<verb>` for commands without an object (for example `dir_job`, `type_job`, `backup`,
`restore`). Commands that start a server or a session (`serve`, `shell`, `mcp`, `manage`) do not become tools. The
tool's input schema comes from the command's arguments, its output is the command's `--json` result, and it calls the
same use case. No tool is written by hand. The server uses the official MCP Python SDK in the pinned version (`mcp`
package).

Changing commands keep the CLI's safety: a tool for a command that needs confirmation has a `yes` argument (default
`false`). Without it the tool changes nothing and returns the warning with scope and effect, like a CLI call without a
terminal (CLI-07). `dry_run` works as in the CLI.

**Why.** One catalog keeps CLI and MCP identical (parity, CLI-01), and the safety rules of the CLI cannot be bypassed
through the agent interface.

**Rejected alternatives.** "Hand-written tools": they drift from the CLI and multiply tests. "Let agents call the CLI
through a shell tool": no schema, no permission profiles, no annotations. "A third-party MCP framework": the official
SDK is the reference implementation and is MIT-licensed.

**Applies when.** Always.

---

## MCP-02 Permission profiles: read, operate, admin

**Rule.** The server runs with one profile, chosen at start with `--profile`:

| Profile | Exposes |
| --- | --- |
| `read` (default) | commands of level `read`: listing, showing, searching, status |
| `operate` | additionally level `operate`: running jobs, importing, creating backups |
| `admin` | additionally level `admin`: deleting, restoring, changing settings and users |

Each command's level comes from the catalog. Tools above the profile are not listed and cannot be called. Commands
with secret arguments (passwords, two-factor setup) are never MCP tools. Schedules are always listed; creating,
changing and deleting them through MCP needs, in addition to the profile, the setting `mcp.schedule_changes`, which
the user decides in planning (PLN-05), is off by default, and can be changed by an administrator in the Vue app or
the CLI, never through MCP (DAT-16).

**Why.** An agent should get the least power that does the job. A read-only default means connecting an agent can
never damage data by accident.

**Rejected alternatives.** "All tools always, rely on the client's approval prompt": users click through prompts.
"Per-tool configuration by the user": too fine-grained to get right; three levels cover the real cases.

**Applies when.** Always.

---

## MCP-03 Tool annotations for changing and destructive tools

**Rule.** Every tool carries the MCP annotations derived from the catalog: `readOnlyHint` for commands that change
nothing, `destructiveHint` for commands that delete or overwrite, `idempotentHint` where repeating is harmless, and
`openWorldHint` for commands that reach outside the program (external tools, network).

**Why.** MCP clients use the annotations to decide what to ask the user before a call. Correct annotations make the
client's safety prompts meaningful.

**Rejected alternatives.** "Leave annotations out": clients then treat every tool alike and either prompt for
everything or for nothing.

**Applies when.** Always.

---

## MCP-04 Every call is logged

**Rule.** Every tool call is logged as the event `mcp_call` (LOG-06) with tool, profile, arguments without secrets,
result (exit code) and duration.

**Why.** When an agent changes data, the user must be able to see afterwards what was done, when and with which
arguments.

**Rejected alternatives.** "Log only changing calls": read calls show what an agent looked at, which matters when
investigating its behaviour.

**Applies when.** Always.

---

## MCP-05 Transport: stdio; HTTP only as a project decision

**Rule.** The server speaks stdio only: the client starts the container with `docker run -i --rm` (or `docker exec
-i`) and talks over standard input and output. An HTTP transport is added only as a decision of the project, recorded
as an ADR, with authentication and the network rules of SEC-07.

**Why.** stdio needs no open port, no authentication and no network exposure; the client's process boundary is the
security boundary.

**Rejected alternatives.** "HTTP by default": an open port that accepts tool calls is an attack surface every program
would have to secure.

**Applies when.** Always.

---

## MCP-06 Client setup documented per AI client

**Rule.** `docs/mcp.md` explains the profiles and contains a ready-to-copy configuration for each common AI client
(for example Claude Code, Claude Desktop, Codex, Gemini CLI, Cursor, VS Code with Copilot), with the `docker run`
command, the volumes and the profile. The configurations are kept current with each release.

**Why.** Users connect agents by copying a configuration, not by reading a protocol specification.

**Rejected alternatives.** "One generic example": every client has its own configuration format and location.

**Applies when.** Always.
