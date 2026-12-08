# Accesses: letting a script, a service or an agent in

How to help the user connect another program: which kind of access, which role, how long, where its secret lives,
how a client signs in by OAuth, and what to do when a token leaked. The rules are UI-18 and SEC-09; the documents for
the user are `docs/api.md` (Access from outside) and `docs/mcp.md`.

## 1. Which kind

| The user wants | Kind | Why |
| --- | --- | --- |
| a script, `curl`, a cron job, a home automation that sends a fixed header | personal access token | one value, nothing to renew |
| a service that speaks OAuth and fetches tokens itself (n8n, an integration platform) | OAuth client (`--kind client`) | the secret stays in the service; its tokens last an hour |
| an AI agent on the same computer as the container | no access: MCP locally with a profile | no port, no token ([guide-mcp.md](guide-mcp.md)) |
| an AI agent elsewhere whose client signs in by OAuth (Claude Code, Codex, Cursor, VS Code …) | MCP connection, made on the consent page | the user sees and allows the client; nothing to copy |
| an AI agent elsewhere whose client only sends a fixed header (n8n's MCP client, an automation) | personal access token | it works at `/mcp` as at the API |
| the program to call another service, or to tell it that something happened | none of these: the block `external-connections` (connections, webhooks) | the program goes out; nobody comes in |

## 2. Talking with the user

Ask what the agent cannot read in the code, one question at a time, with a recommendation (`aquarium-questions`):

1. **What should it do?** Read the status, start backups, import data … The commands it needs decide the role.
2. **From where?** The same computer, the home network, the internet. It decides local MCP or the network, and
   whether HTTPS is a precondition (it is from another machine).
3. **For how long?** A test for a day, a service for a year, or until revoked.

Then recommend: the kind of §1, the least role of §3, an expiry, and one access per program. The user creates it,
in the app on the "Accesses" page of their profile (after confirming the password), or in a terminal of the
container, which has no user of its own and so names the user:

```bash
docker exec -it <container> myprog new access backup-n8n --kind client --role backup-runner --days 365 --user anna
```

The answer shows the token, or the client ID and secret, once; the program keeps only their hash. The agent never
asks the user to paste it into the chat and never writes it anywhere; it says where it belongs (§5).

**In development** the agent checks the outside face with the tests (`tests/support/mcp_client.py`), not with a token
of a user. If a check against the running development instance needs one, it uses a test account, revokes the access
right after, and never does this in a user's running program.

## 3. The role

| Role | Gives | Typical |
| --- | --- | --- |
| `read` | the commands of level `read`: lists, `status`, reading settings | a dashboard, a monitor, an agent that answers questions |
| `operate` | also level `operate`: run, stop and continue jobs, schedules, the event table | an automation that starts work |
| a custom role | exactly the commands an administrator ticked, of any level | "only backups", "only imports" |
| `admin` | never for an access | — |

- An access runs what its role **and** its user's role grant at each call: a user who loses a right loses it for their
  accesses at once, and an access of an administrator is still never `admin`.
- A custom role for one job is often the best answer: `new role backup-runner --like read --allow 'backup,type job'`
  gives an automation the nightly backup and nothing else. `dir access --json` names under `offer.roles` the roles the
  user may give, each with whether it holds commands of level `admin`; the program says plainly what stays closed from
  outside all the same.
- Never through an access, whatever the role: a `reauthenticate` command, `inside_only` commands, managing users,
  roles and accesses.

## 4. Expiry and renewal

- 90 days is preselected; `--days <n>` (1 to 3650) or `--never`. Recommend an expiry for everything that is not a
  long-running service; "never" is shown in every list so that it is seen.
- An expired access answers `401` and stays listed, marked, until it is revoked.
- **Renewing** is creating a new access, putting its secret where the old one was, then `del access <old>`. Role and
  expiry change the same way; an access is never edited.

## 5. Where the secret lives

| The caller | Keep it in |
| --- | --- |
| a script on a computer | an environment variable from the user's secret store or a file only the user reads; the script reads `os.environ["AQUARIUM_TOKEN"]` |
| a container | a Docker secret, read from `/run/secrets/<name>` |
| n8n and similar services | the service's own credential store |
| an MCP client | the client's environment variable syntax (`${AQUARIUM_TOKEN}`, `bearer_token_env_var`), never the token in a shared configuration file ([guide-mcp.md](guide-mcp.md)) |

Never in the repository, a `.env` that is committed, a test, a log line, an issue or the chat.

**A token leaked:** `del access <name>` at once (it ends the token and, for a client, the tokens it holds), then look
at what it did: `dir audit --access <name>` and the events `access_first_used` and `access_refused`. Create a new access
only afterward.

## 6. OAuth clients (client credentials)

The service sends client ID and secret as HTTP Basic to `POST /o/token/` with `grant_type=client_credentials` and
gets a bearer token for an hour; on `401` it fetches a new one. `scope` is left out, or names the access's own role
(`invalid_scope` otherwise). `/.well-known/oauth-authorization-server` names the addresses.

**n8n:** a credential "OAuth2 API" with the grant type "Client Credentials", the token address
`https://<host>/o/token/`, client ID and secret, scope empty, "Authentication" set to "Header"; an "HTTP Request" node
calls `https://<host>/api/v1/<verb>/<object>` with it. A personal access token works as the credential "Bearer Auth".
Calls from the program to n8n are webhooks (`external-connections`), not an access.

## 7. MCP connections and the consent page

An MCP client over the network signs its user in with the authorization code and PKCE (OAuth 2.1):

1. The client calls `/mcp` without a token; the answer `401` names `/.well-known/oauth-protected-resource/mcp`.
2. The client reads where to sign in and opens the program's consent page in the user's browser.
3. The user signs in, confirms the password, sees the client's name and the address it sends them back to, and allows
   it with a role and an expiry. That creates the access "MCP connection" of this user and client; allowing the same
   client again replaces it.
4. The client gets tokens for `/mcp` alone, an hour each, renewed while the connection lasts.

A client gets that far only as an administrator allows, with two settings only people change (`change="person"`,
FMT-07), both off at first and read at each request:

| Setting | Lets in | Recommend when |
| --- | --- | --- |
| `mcp.client_ids` | the clients whose metadata document (an `https` address) is listed; fetched only once listed | the client's documentation names such an address: the narrowest way |
| `mcp.open_registration` | any client that registers itself (RFC 7591), at most 10 per address and hour | the client only registers itself: turn it on for the sign-in, off again afterward |

A client that came by itself and that nobody allowed within a week goes with the clean-up. A client may send the user
back only to `https` or to their own computer (`http` to loopback). The agent explains which setting the user's client
needs and the administrator sets it (`set mcp.client_ids <address>`, or the settings page); the agent never sets it.

`mcp.schedule_changes` (agents may create, change and delete schedules) is the third setting of the same kind; it is
decided in planning (`mcp_schedule_changes`, PLN-05) and stays off unless the user chose it.

## 8. Administrators, users and HTTPS

- Administrators list the accesses of every user (`dir access`, the administration's page "Accesses") and revoke them
  (`del access <name> --user <user>`). Nobody creates an access for another user; only the terminal does, for a user
  it names.
- Deleting a user revokes their accesses (`access_revoked` with `reason=user_deleted`).
- A token travels in every request. From another machine the program belongs behind the reverse proxy with HTTPS
  (SEC-07); without it the call works, but `access_without_https` is logged and the status page warns. Calls from the
  container's own computer need no HTTPS.
