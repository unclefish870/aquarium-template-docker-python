# MCP server (MCP)

The MCP server makes the program usable by AI agents through the Model Context Protocol. It belongs to the block
`external-access` (BLK-02): it is there when other programs are to reach the program from outside
(`external_access`, PLN-05), together with the external API and the API reference, and gone without it. Load this
file whenever commands change and the block is kept.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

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

A long-running command (`queued`, DAT-10) answers at once with its job's number, as the API does, and advises asking
`type_job` every 10 seconds at most; `type_job` shows the job and, once it ended, the command's result. An export
(`export <object>`, `export preference`, `export setting`) carries its file in the result as an embedded resource
(`text/csv` or `application/json`) and removes it like the CLI does; a file above 5 MB stays to be fetched otherwise,
and the result says so. Tool descriptions are English; messages come in the program's language, as in the terminal.

**Why.** One catalog keeps CLI and MCP identical (parity, CLI-01), and the safety rules of the CLI cannot be bypassed
through the agent interface. Clients stop a tool call after a minute or so; a job's number never runs into that limit.

**Rejected alternatives.** "Hand-written tools": they drift from the CLI and multiply tests. "Let agents call the CLI
through a shell tool": no schema, no permission profiles, no annotations. "A third-party MCP framework": the official
SDK is the reference implementation and is MIT-licensed. "Wait for a job as the CLI does": the client's time limit
would cut the answer off while the job runs on. "MCP in the core, without the question": an agent that can
call the program is access from outside, and the user decides on it once for all three ways (BLK-02).

**Applies when.** With the block `external-access`.

---

## MCP-02 Permission profiles locally, the access's role over the network

**Rule.** Started locally (stdio, MCP-05), the server runs with one profile, chosen at start with `--profile`:

| Profile | Exposes |
| --- | --- |
| `read` (default) | commands of level `read`: listing, showing, searching, status |
| `operate` | additionally level `operate`: running jobs, importing, creating backups |
| `admin` | additionally level `admin`: deleting, restoring, changing settings and users |

Each command's level comes from the catalog. Tools above the profile are not listed and cannot be called. Locally
there is no sign-in: whoever can run `docker exec` in the container is the terminal (CLI-07), and the profile only
narrows what the agent gets; the calls run as the terminal with the profile's role, so that the use cases narrow too
(with `read` or `operate`, `set` changes no setting of the program). Over the network (MCP-05) there is no profile: the server lists and runs what the role of
the access it was signed in with grants, at most what its user's role grants and never `admin` (UI-18), checked for
every call in the one place every way goes through (UI-04). Commands with secret arguments (passwords, two-factor
setup), commands marked `reauthenticate` and the commands that manage accesses are never MCP tools, locally or over
the network. Schedules are always listed; creating, changing and deleting them through MCP needs, in addition to the
profile or the role, the setting `mcp.schedule_changes`, which the user decides in planning (PLN-05), is off by
default, and can be changed by an administrator in the Vue app or the CLI, never through MCP (DAT-16): it has
`change="person"` in the settings definition (FMT-07), which `set` and `import setting` keep away from every agent.

**Why.** An agent should get the least power that does the job. A read-only default means connecting an agent can
never damage data by accident. Over the network the agent acts for a user, so it can never do more than that user,
and an access can be revoked without touching the user.

**Rejected alternatives.** "All tools always, rely on the client's approval prompt": users click through prompts.
"Per-tool configuration by the user": too fine-grained to get right; three levels and the custom roles cover the real
cases. "A profile over the network too": a profile is chosen by whoever starts the server, over the network that would
be the caller.

**Applies when.** With the block `external-access`.

---

## MCP-03 Tool annotations for changing and destructive tools

**Rule.** Every tool carries the MCP annotations derived from the catalog: `readOnlyHint` for commands that change
nothing, `destructiveHint` for commands that delete or overwrite, `idempotentHint` for commands whose catalog entry
says `idempotent` (calling again changes nothing more), and
`openWorldHint` for commands that reach outside the program (external tools, network).

**Why.** MCP clients use the annotations to decide what to ask the user before a call. Correct annotations make the
client's safety prompts meaningful.

**Rejected alternatives.** "Leave annotations out": clients then treat every tool alike and either prompt for
everything or for nothing.

**Applies when.** With the block `external-access`.

---

## MCP-04 Every call is logged

**Rule.** Every tool call is logged as the event `mcp_call` (LOG-06) with tool, profile or, over the network, the
user and the access, arguments without secrets, result (exit code) and duration; a changing call is in the audit
with the same user and access (LOG-14).

**Why.** When an agent changes data, the user must be able to see afterward what was done, when and with which
arguments.

**Rejected alternatives.** "Log only changing calls": read calls show what an agent looked at, which matters when
investigating its behavior.

**Applies when.** With the block `external-access`.

---

## MCP-05 Transport: stdio locally, Streamable HTTP signed in through OAuth over the network

**Rule.** Locally the server speaks stdio: the client starts it with `docker exec -i <container> myprog mcp --profile
…` (or `docker run -i --rm` with the volumes) and talks over standard input and output, without sign-in (MCP-02).

Over the network `serve` starts, only with the block, a Granian with `--interface asgi` on a Unix socket of its own and
MCP's Steward on port 8081 in front of it, children it supervises and restarts like the others (UI-02, CTR-15); every
Granian names its interface (`wsgi` for the web), never Granian's default. MCP's Steward does for MCP what the web's
does: it holds the requests, sends each again with the same request ID until an answer comes, and holds as many at once
as their bodies fit into 2.5% of the container's memory, between 8 and 64; a tool call that changes data runs once,
with its answer in the commit of its change (CTR-15). The Granian serves the Streamable HTTP app of the MCP SDK at
`/mcp`, stateless and with JSON answers: no session per client in memory, no stream held open through a proxy, and a
long command answers with its job (MCP-01). Django stays WSGI on port 8080, unchanged. The tools call the same use cases
through `sync_to_async(thread_sensitive=True)` and close stale database connections around each call. Uvicorn is never
used: the program hands the SDK's ASGI app to Granian and never calls the SDK's own runners (a structural test refuses
`import uvicorn`). A reverse proxy sends `/mcp` to 8081 and everything else to 8080.

In front of the SDK's app stands the program's own door: it checks `Host` and `Origin` against `web.allowed_hosts` as
Django does (DNS rebinding, SEC-08), answers the metadata of `/mcp` as a protected resource
(`/.well-known/oauth-protected-resource/mcp`, RFC 9728; Django answers the same address for a proxy that sends only
`/mcp` to 8081), and signs the bearer token in through the same check as the API's door (UI-18): the sign-in
throttle, the event `access_refused`, the warning without HTTPS. A tool then runs with what the access's role and its
user's role grant now (MCP-02); calls count per user and per access, and the audit names both (MCP-04).

Every call over the network carries a bearer token: one from the MCP authorization, which `django-oauth-toolkit`
provides (UI-18): OAuth 2.1 with PKCE, the metadata of the authorization server (RFC 8414) and of the protected
resource (RFC 9728); or the token of an access the user already has (a personal access token, or an OAuth client's
token), for a client that sends a fixed `Authorization` header. A token issued for a resource (RFC 8707) works only
there: one for `/mcp` never at the API, one for the API never at `/mcp`; the consent signs for `/mcp` alone, also when
the client names no resource. A client comes only as far as an administrator allows it, with two settings no agent
changes (`change="person"`), both off at first and read at each request: `mcp.client_ids` lists the addresses of
client metadata documents (CIMD) that may serve as a client ID, fetched only once listed; `mcp.open_registration` lets
any client register itself (RFC 7591), at most ten per address and hour, and one nobody allowed goes after a week. The
metadata name each way only while it is open. A client sends the user back only to `https` or to the user's own
computer (`http` to loopback, any port, RFC 8252), checked when it registers and at every sign-in. The user approves
it on the consent island (UI-03) with a role and an expiry, which creates the access "MCP connection" (UI-18, SEC-09);
its tokens last an hour, its refresh tokens rotate and end with the connection. HTTPS is a precondition (SEC-07). The OAuth sign-in needs `/mcp` and the authorization server under one
origin, which the reverse proxy gives; on port 8081 directly, only a token in the header works. The documentation
names stdio and a local client first.

**Why.** stdio needs no open port and no sign-in; the client's process boundary is the security boundary, and most
agents run on the same machine. An agent elsewhere (a chat app, an automation with an AI step) reaches the program
over the network the same way as a script reaches the external API: signed in by the same tool, held to a role,
revocable. A second process keeps the web server and Django synchronous, as everything else expects.

**Rejected alternatives.** "HTTP for every program": an open port that accepts tool calls is an attack surface every
program would have to secure. "A sign-in of its own for MCP": a second way to sign in next to the external API.
"MCP inside the web server's process": a Granian process serves one interface, and Django would have to become ASGI
for one way in. "Uvicorn": a second server (STK-07). "The SSE transport": replaced by Streamable HTTP in the protocol.
"Sessions with a stream per client": memory per client, a session to bind to its user, and the server has nothing to
send on its own. "The SDK's own token check": it sees neither the client's address for the sign-in throttle nor the
origin a request came through. "Only tokens of the MCP sign-in": many clients and automations send a fixed header,
and an access of the user is held to the same role and revoked the same way. "Open registration by default": anyone
who reaches the port could fill the program with clients and send its users consent pages. "Registration by a
signed-in administrator": no MCP client can carry an administrator's session, so the way would stay unused.

**Applies when.** With the block `external-access`.

---

## MCP-06 Client setup documented per AI client

**Rule.** `docs/mcp.md` explains the profiles, the roles of accesses over the network and how a client is signed in
and revoked, and contains a ready-to-copy configuration for each common AI client (for example Claude Code, Claude
Desktop, Codex, Gemini CLI, Cursor, VS Code with Copilot): locally with the `docker exec` command and the profile,
first, and over the network with the address of `/mcp`. The configurations are kept current with each release.

**Why.** Users connect agents by copying a configuration, not by reading a protocol specification.

**Rejected alternatives.** "One generic example": every client has its own configuration format and location.

**Applies when.** With the block `external-access`.
