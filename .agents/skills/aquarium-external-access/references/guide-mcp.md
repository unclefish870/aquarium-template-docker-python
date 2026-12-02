# MCP: connecting AI agents

How an AI agent reaches the program through its MCP server, locally and over the network, how the reverse proxy
carries it, how `docs/mcp.md` stays right for every client, and what to do when it does not work. The rules are
MCP-01 to MCP-06; the user's document is `docs/mcp.md`, the proxy rules are in `docs/installation.md` ("MCP and
accesses from outside").

## 1. Local or over the network

| Question | Local (stdio) | Over the network (Streamable HTTP) |
| --- | --- | --- |
| Where does the agent run? | on the computer with the container | another computer, a service such as n8n, a cloud client |
| What must be open? | nothing: the client runs `docker exec -i` | port 8081 behind a reverse proxy with HTTPS |
| Who is it? | the terminal, narrowed to a profile | a user, through an access or an MCP connection |
| How much may it do? | `read` (default), `operate`, `admin` | the access's role within its user's, never `admin` |

Recommend local whenever the agent runs on the same computer: it needs no port, no proxy and no token, and the
client's process boundary is the security boundary. Recommend the network only for an agent that cannot run there.

## 2. Locally

```bash
docker exec -i <container> myprog mcp --profile read
```

- The client starts this command and talks over standard input and output; `mcp` ends when the client goes away
  (`mcp_started`, `mcp_stopped`). `-i` is needed, `-t` must not be there (a terminal would garble the protocol).
- **The profile** is the most the agent may do. `read` lists and reads; `operate` also runs, stops and continues jobs;
  `admin` everything, backups and restores too. Start with `read`, raise it for a named need, and say what the new
  profile adds.
- The calls run as the terminal with the profile's role: with `read` or `operate`, `set` changes no setting of the
  program, only what that role may change.
- **The container's name** is what `docker ps` shows; Compose names it `<folder>-app-1`. On Windows with Docker only
  in WSL, the client starts `wsl` with the arguments `docker exec -i …`.

## 3. Over the network

- `serve` starts, only with the block, MCP's Steward on port 8081 and a Granian with `--interface asgi` behind it on a
  socket of its own; both are supervised and restarted like the web's. Django stays WSGI on 8080. No other server, no
  `uvicorn`, no SDK runner.
- `compose.yaml` has the port line for 8081 commented out (`${HOST_BIND:-127.0.0.1}:8081:8081`). Open it only together
  with the reverse proxy; a port on `0.0.0.0` without HTTPS sends every token in clear text.
- **The door** in front of the SDK's app checks `Host` and `Origin` against `web.allowed_hosts` (SEC-08), answers the
  metadata at `/.well-known/oauth-protected-resource/mcp`, and signs the bearer token in through the same check as the
  API: the sign-in throttle, `access_refused`, the warning without HTTPS.
- **Stateless and JSON:** no session per client, no server-sent events, no stream held open through the proxy. A long
  command answers with its job's number; the agent follows it with `type_job`.
- **Once:** MCP's Steward gives each call a request ID and sends it again when the process ended in the middle; a
  changing call runs exactly once, its answer stored in the commit of its change (CTR-15).

## 4. The reverse proxy

One host name, two targets: `/mcp` to 8081, everything else to 8080. The ready rules for Caddy, nginx and Traefik are
in `docs/installation.md`; the agent copies them from there and adapts the service name and host, never writes new
ones from memory.

- **Under a path** (`web.base_path`, for example `/aquarium`): MCP answers at `/aquarium/mcp`, and the proxy also
  sends `/.well-known/oauth-authorization-server/aquarium` and `/.well-known/oauth-protected-resource/aquarium/mcp` to
  8080, before another program's rule takes `/.well-known/`. Without them no MCP client finds the sign-in; a fixed
  token works all the same.
- **Headers:** `Host`, `X-Forwarded-For` and `X-Forwarded-Proto` as for the web; MCP trusts the same proxies.
- **Cloud clients** (a connector of a chat app) reach the program from the provider's servers, not from the user's
  computer: the program must then be reachable from the internet on 443. For a program in the home network, say so
  and recommend the local way or a client on the user's computer.

## 5. `docs/mcp.md` and the client configurations (MCP-06)

`docs/mcp.md` explains the profiles, the roles over the network, signing in and revoking, and has a ready configuration
per common client (Claude Code, Claude Desktop, Codex, Gemini CLI, Cursor, VS Code with Copilot, n8n): first locally
with `docker exec` and the profile, then over the network with a token from an environment variable, then with the
client's own sign-in.

- **The program's name and examples** follow the project: the CLI name for `myprog`, the program's container name, its
  host name.
- **Another client, or a client whose settings look different from `docs/mcp.md`:** the user shows the client's
  settings for MCP servers (the screen or its file); the agent fills in the same three parts as for the clients above
  (the `docker exec` command with the profile, the address of `/mcp`, the token from an environment variable wherever
  the client can), the local way first, and says where the file lives (user or project) and that a project file is
  shared.
- **Before a version is published** (and in the closing milestone) every configuration of `docs/mcp.md` for a client
  the user works with is tried once, and corrected where it fails (MCP-06).
- **A changed tool list** (a new closed command, a new limit, a changed profile) changes the tables of `docs/mcp.md`
  in the same commit, in every documentation language (DOC-06).

## 6. Troubleshooting

| What the user sees | Why | What to do |
| --- | --- | --- |
| the local client starts nothing, "No such container" | wrong container name, or the program is not running | `docker ps`; `docker compose up -d`; the name in the configuration |
| the local client hangs or reports garbage | `-t` in the command, or a wrapper prints to standard output | `docker exec -i` without `-t`; nothing else may write to stdout |
| a tool is missing | the profile or role is too small, it is `inside_only`, `reauthenticate` or takes a secret, or a schedule change with `mcp.schedule_changes` off | a larger profile or another role for a named need; the closed ones stay closed |
| `401` with `resource_metadata` | no token, or it is wrong, expired or revoked | a new access, or sign in again; `access_refused` names the reason |
| the sign-in says the client is not allowed | neither `mcp.client_ids` nor `mcp.open_registration` lets it in | the administrator sets one ([guide-accesses.md](guide-accesses.md) §7) |
| `invalid_target`, or below a path no way to sign in | the client uses `/mcp` without the base path, or the proxy lacks the two `.well-known` rules | the address with the path; the proxy rules of §4 |
| `400` or `403` before any tool | the host name is not in `web.allowed_hosts`, or the call came from a web page of another site | add the host name; call from the client, not a page |
| `429` | too many wrong tokens from the address, or too many calls of an expensive command | wait `Retry-After`; fix the token; `calls_per_minute` holds per user and per access |
| `access_without_https` in the log, a warning on the status page | a token traveled from another machine without HTTPS (`via=direct` or `via=proxy`) | the reverse proxy with HTTPS, sending `X-Forwarded-Proto` |
| a tool fails with an error ID | an error of the command | `type_error <id>` (profile `operate` or `admin`, or a role that allows it), or the log |
| a long command "times out" in the client | the client waited for the command | it answers with the job's number; `type_job` until it ended |

`dir event`, `dir audit --via mcp` and `dir audit --access <name>` show what agents did; every call is the event
`mcp_call` with tool, profile or user and access, arguments without secrets, exit code and duration (MCP-04).

## 7. What the agent of the user meets

The program tells a connected agent how to use it: the server's instructions say that a tool that asks first needs
`yes: true` after the preview has been shown, and how often to ask about a job; each tool's description is the
command's English text (`aquarium-backend`, CLI-11). When the agent improves those texts, every connected agent
benefits at its next `tools/list`, without a change of the client.
