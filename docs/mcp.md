# MCP server

## Overview

For everyone who lets AI agents such as Claude Code, Codex or Cursor operate the program: how an agent connects to
the MCP server, locally or over the network, what it may do, how each client is set up, and what helps when it
fails. The same commands on the command line are in [cli.md](cli.md), over HTTP in [api.md](api.md).

## Tools

Every command of the catalog is an MCP tool named `<verb>_<object>` (`dir_job`, `type_error`), with the command's
arguments as its input and its `--json` result as its output (MCP-01). The tools call the same use cases as the CLI
and the API; no tool is written by hand. `tools/list` names them all, with hints for tools that change or delete
something (MCP-03).

Never a tool: the sessions (`serve`, `shell`, `mcp`, `manage`), commands with a secret argument such as a password,
commands that ask for the signed-in user's password again, and the commands that manage accesses. Every call is logged
as `mcp_call` with its tool, its arguments without secrets and its result, and a changing call is in the audit log
([operations.md](operations.md)).

## Two ways to connect

There are two ways to connect an agent:

| | Locally | Over the network |
| --- | --- | --- |
| Where the agent runs | on the computer with the container | on another computer, or a service such as n8n |
| How | the agent starts `docker exec -i <container> aquarium mcp --profile read` and talks over standard input and output | Streamable HTTP at `https://<host>/mcp`, port 8081 of the container, behind a reverse proxy |
| Sign-in | none: whoever may run `docker exec` is the terminal | a bearer token of an access, or the client's own sign-in (OAuth) |
| What the agent may do | the profile chosen at start | the role of its access, within the role of its user |

Use the local way whenever the agent runs on the same computer: it needs no port, no proxy and no token.

## Locally: profiles

`aquarium mcp --profile <profile>` starts the server for one client; it ends when the client goes away
(`mcp_started`, `mcp_stopped`). The profile decides which tools the agent sees:

| Profile | Tools |
| --- | --- |
| `read` (default) | the commands of level `read`: lists, `status`, `health`, jobs, reading settings |
| `operate` | also those of level `operate`: run, stop and continue jobs, schedules, `dir_event` and `type_error` |
| `admin` | every tool: backups, restores, settings, users |

A tool above the profile is not listed and cannot be called. The calls run as the terminal with the profile's role, so
with `read` or `operate` `set` changes no setting of the program. Start with `read` and give more only when the agent
needs it. Schedules are always listed; creating, changing and deleting them needs, besides the profile, the setting
`mcp.schedule_changes`, which only an administrator changes, never an agent (`change="person"`,
[configuration.md](configuration.md)).

The container's name is what `docker ps` shows; Compose names it `<folder>-app-1`, the examples below use
`aquarium-app-1`. On Windows with Docker only in WSL (no Docker Desktop), the client starts `wsl` with the arguments
`docker exec -i …` instead of `docker`.

## Over the network

An agent on another machine reaches the program over the network on port **8081** of the container (`/mcp`), next to
the web on 8080: `serve` starts MCP's Steward on 8081 and behind it a Granian with MCP on a socket of its own, and
restarts both like the others. As for the web, the Steward gives every call a request ID and sends it again when the
process ended in the middle; a tool call that changes data runs exactly once. `compose.yaml` does
not publish 8081; the line is there, commented out. Run it behind a reverse proxy with HTTPS that sends `/mcp` to 8081
and everything else to 8080, under one host name ([installation.md](installation.md#reverse-proxy-and-https)). Below a
path of a shared host name (`web.base_path`, for example `/aquarium`) the server's address is
`https://nas.example.org/aquarium/mcp`; use it in every example below, and let the proxy send the two addresses of the
sign-in at the root to the program ([installation.md](installation.md#mcp-and-accesses-from-outside)).

Every call needs a bearer token. The agent then uses what its access's role and its user's role grant now, never
`admin`; there is no profile over the network. There are two ways to a token:

- **A token of an access** (`new access <name> --role read`, or the page "Accesses" of your profile), which the client
  sends as a fixed header `Authorization: Bearer <token>`. It works with every client, also directly on 8081 without
  the proxy. `del access` ends it.
- **The sign-in of the MCP client** (OAuth 2.1 with PKCE): the client opens the program's consent page in your
  browser; you sign in, confirm your password, see the client's name and the host it sends you back to, and allow it
  with a role and an expiry (90 days unless chosen otherwise). That creates the access "MCP connection" of you and this
  client, listed and revoked like the others; allowing the same client again replaces it. Its tokens last an hour and
  renew themselves while the connection works; they count for `/mcp` only, never for the API.

A client may only sign in as far as an administrator allows it, with two settings that count at once:

- `mcp.client_ids` lists the addresses of client metadata documents (`https`), which a client such as Claude names as
  its client ID (`set mcp.client_ids <address>`; the client's documentation names its address).
- `mcp.open_registration` lets any client register itself, at most 10 per address and hour (`mcp_client_registered`).

Both are off at first, and an agent never changes them. Which way a client uses, its own documentation says; when in
doubt, turn on `mcp.open_registration` for the sign-in and off again afterward. A client that came by itself and that
nobody allowed within a week goes with the clean-up (`data_pruned`, `mcp_clients`), and so do expired tokens and codes
and refresh tokens rotated more than 7 days ago (`oauth_rows`); until then, a rotated refresh token that comes again
ends every token of its sign-in. A client sends you back only to an `https` address or to your own computer
(`http://localhost` or `127.0.0.1`, any port).

Without a token the server answers `401` and names `/.well-known/oauth-protected-resource/mcp`, where a client reads
how to sign in; wrong tokens wait like wrong passwords (`access_refused`), and the calls count per user and per access.
The sign-in needs the address that your browser and the client both reach, the reverse proxy; directly on 8081 only a
token of an access works. The server is stateless and answers in JSON, without server-sent events.

**Revoking.** `del access <name>` (or the page "Accesses") ends a token or an MCP connection at once, also the tokens
the client holds. An administrator revokes the accesses of every user. Deleting a user revokes their accesses.

## Setup per client

Each client first locally, then over the network. Replace `aquarium-app-1` with the container's name and
`nas.example.org` with the program's host name. Over the network the examples read the token from the environment
variable `AQUARIUM_TOKEN` wherever the client can, so that no token stands in a file you share; set it in your shell
profile or your system's secret store. These formats follow each client's documentation as of this release.

### Claude Code

Locally (`--scope project` writes `.mcp.json` into the project, for everyone who works on it; leave it out for you
alone):

```bash
claude mcp add --transport stdio --scope project aquarium -- docker exec -i aquarium-app-1 aquarium mcp --profile read
```

```json
{
  "mcpServers": {
    "aquarium": {
      "type": "stdio",
      "command": "docker",
      "args": ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
    }
  }
}
```

Over the network with a token:

```bash
claude mcp add --transport http aquarium https://nas.example.org/mcp --header 'Authorization: Bearer ${AQUARIUM_TOKEN}'
```

```json
{
  "mcpServers": {
    "aquarium": {
      "type": "http",
      "url": "https://nas.example.org/mcp",
      "headers": {"Authorization": "Bearer ${AQUARIUM_TOKEN}"}
    }
  }
}
```

Over the network with the sign-in: add it without `--header`, then run `/mcp` in Claude Code (or `claude mcp login
aquarium` in a shell) and allow it on the consent page.

### Claude Desktop

Locally, in `claude_desktop_config.json` (Settings, Developer, "Edit Config"; on macOS in
`~/Library/Application Support/Claude/`, on Windows in `%APPDATA%\Claude\`):

```json
{
  "mcpServers": {
    "aquarium": {
      "command": "docker",
      "args": ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
    }
  }
}
```

Over the network, Claude Desktop adds the server as a custom connector ("Customize", "Connectors", "Add custom
connector") with the address `https://nas.example.org/mcp`, signed in with OAuth or with a request header
`Authorization: Bearer <token>`. A connector is reached from Anthropic's cloud, not from your computer: the program
must be reachable from the internet on port 443. For a program in your home network, use the local way.

### Codex

Locally:

```bash
codex mcp add aquarium -- docker exec -i aquarium-app-1 aquarium mcp --profile read
```

which writes to `~/.codex/config.toml` (a project's `.codex/config.toml` works too):

```toml
[mcp_servers.aquarium]
command = "docker"
args = ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
```

Over the network with a token from the environment:

```toml
[mcp_servers.aquarium]
url = "https://nas.example.org/mcp"
bearer_token_env_var = "AQUARIUM_TOKEN"
```

Over the network with the sign-in: leave out `bearer_token_env_var` and run `codex mcp login aquarium`.

### Gemini CLI

Locally, in `~/.gemini/settings.json` (for you) or the project's `.gemini/settings.json`:

```json
{
  "mcpServers": {
    "aquarium": {
      "command": "docker",
      "args": ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
    }
  }
}
```

Over the network with a token (Gemini CLI writes the header as given, so keep it in your user settings, not in a
project):

```bash
gemini mcp add --scope user --transport http --header "Authorization: Bearer $AQUARIUM_TOKEN" aquarium https://nas.example.org/mcp
```

Or by hand in `settings.json`, where Gemini CLI fills in `${AQUARIUM_TOKEN}` from the environment when it starts:

```json
{
  "mcpServers": {
    "aquarium": {
      "httpUrl": "https://nas.example.org/mcp",
      "headers": {"Authorization": "Bearer ${AQUARIUM_TOKEN}"}
    }
  }
}
```

Over the network with the sign-in: leave out the header and run `/mcp auth aquarium` in Gemini CLI. The sign-in needs a
browser on the same computer.

### Cursor

Its maker has called it Grok Build since November 2026; the files keep their names. In `.cursor/mcp.json` of the
project, or `~/.cursor/mcp.json` for every project. Locally:

```json
{
  "mcpServers": {
    "aquarium": {
      "type": "stdio",
      "command": "docker",
      "args": ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
    }
  }
}
```

Over the network with a token from the environment:

```json
{
  "mcpServers": {
    "aquarium": {
      "url": "https://nas.example.org/mcp",
      "headers": {"Authorization": "Bearer ${env:AQUARIUM_TOKEN}"}
    }
  }
}
```

As of this release, Cursor leaves `${env:NAME}` unresolved when the name ends in `_TOKEN`, `_KEY` or `_SECRET`, in
any case, and sends the text as it stands, which the program answers with 401: for Cursor, keep the token in a variable
whose name ends otherwise, such as `AQUARIUM_MCP_BEARER`, and name that one in `headers`.

Over the network with the sign-in: leave out `headers`; Cursor offers the sign-in on its page Customize.

### VS Code with GitHub Copilot

In `.mcp.json` at the root of the workspace, or `~/.copilot/mcp-config.json` for every workspace (the older
`.vscode/mcp.json` with the key `servers` is being phased out). Locally:

```json
{
  "mcpServers": {
    "aquarium": {
      "type": "stdio",
      "command": "docker",
      "args": ["exec", "-i", "aquarium-app-1", "aquarium", "mcp", "--profile", "read"]
    }
  }
}
```

Over the network with a token from the environment:

```json
{
  "mcpServers": {
    "aquarium": {
      "type": "http",
      "url": "https://nas.example.org/mcp",
      "headers": {"Authorization": "Bearer ${AQUARIUM_TOKEN}"}
    }
  }
}
```

Over the network with the sign-in: leave out `headers`; VS Code opens the browser at the first connection.

### n8n

n8n runs as a service of its own, so it connects over the network only. In an AI agent's workflow, add the node "MCP
Client Tool" (or "MCP Client" for a single call) with the address `https://nas.example.org/mcp`, the server transport
HTTP (not SSE: the program offers no server-sent events), and the authentication "Bearer Auth" with the token of an
access. Give n8n an access of its own with the least role it needs (`new access n8n --role read`), so that you can
revoke it alone. A workflow that only calls commands, without an agent, uses the API instead ([api.md](api.md),
Examples).

## Troubleshooting

| What you see | Why | What to do |
| --- | --- | --- |
| The local client starts nothing, or "No such container" | the container's name is wrong, or the program does not run | `docker ps`; start it with `docker compose up -d` |
| A tool is missing | the profile or the role is too small, or it is never a tool (above) | start with `--profile operate`, or give the access another role |
| `401` with `resource_metadata` | no token, or it is wrong, expired or revoked | a new token of an access, or sign in again |
| The sign-in says the client is not allowed | neither `mcp.client_ids` nor `mcp.open_registration` lets it in | an administrator sets one of them (above) |
| `429` | too many wrong tokens from this address, or too many calls | wait the seconds `Retry-After` names; fix the token |
| `400` or `403` before any tool | the host name is not in `web.allowed_hosts`, or the request came from a web page of another site | add the host name; call it from the client, not a browser page |
| `access_without_https` in the log | a token traveled without HTTPS from another machine | put the program behind the reverse proxy with HTTPS |
| Below a path the client finds no way to sign in, or its sign-in says `invalid_target` | the proxy does not send `/.well-known/oauth-…/<path>` to the program, or the client uses `/mcp` without the path | add the two rules of the proxy; use the address with the path |

A tool that fails names its error ID and the `type_error` call that shows it (profile `operate` or `admin`, or a role
that allows `type error`).

## See also

- [cli.md](cli.md): every command, and so every tool, with its arguments.
- [api.md](api.md): the same commands over HTTP, and the accesses from outside.
- [configuration.md](configuration.md): the settings `mcp.*` and `web.allowed_hosts`.
- [installation.md](installation.md): the reverse proxy for MCP and the accesses from outside.
- [operations.md](operations.md): the audit log and the events of the accesses.
- [README.md](README.md): every document with one sentence.
