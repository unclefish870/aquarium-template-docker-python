# Security (SEC)

Everything that comes from outside is hostile until it is checked. The rules derive from this threat model, so that
agents can recognize new cases too. Load this file throughout the build and for every security gate.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## SEC-01 Threat model: everything from outside is hostile until checked

**Rule.**

| Input | Danger | Countermeasure |
| --- | --- | --- |
| File names | a name like `-delete.jpg` read as a tool option; path traversal; control characters | `--` before file paths or absolute paths; `resolve()` plus root check (SEC-03) |
| File contents, metadata | manipulated metadata blocks, huge files, archive bombs | size limits, timeouts, defensive parsing of tool output |
| Settings and configuration files | manipulated XML or YAML | defusedxml, `safe_load`, key whitelist (FMT) |
| Tool outputs | unexpected format, encoding garbage | translated into domain types; anything unknown is an error |
| Web requests | XSS, CSRF, host header attacks, brute force | SEC-08, SEC-09 |
| AI agents through MCP | calls beyond what the user intended | profiles, annotations, `yes` argument, logging (MCP) |
| Programs from outside (block `external-access`) | a stolen or guessed token, an access with more rights than it needs, a token read on a plain connection, a forgotten access that still works | a bearer token only below `/api/v1/`, one role per access within its user's and never `admin`, never `reauthenticate` or managing accesses, hashes only, an expiry and revocation, the throttle, HTTPS or a plain warning, every access and call in the audit (UI-18, SEC-07, SEC-09) |
| Services the program calls | an address that leads into the home network's router or a cloud's metadata, a redirect elsewhere, a token in a log line, a command sent twice, a huge or hostile answer | one way with only the connection's host, no redirect to another host, no loopback or link-local address, time limits, a limited answer read as foreign input, retries only of what does no harm twice, the secret masked and encrypted, administrators only (UI-20) |
| Supply chain | manipulated binaries or packages | lock files with checksums, 5 days of waiting time for new versions (a security fix at once), only `fetch` with network, pip-audit and npm audit |
| The program's own errors | half-written files | atomic writes, backup before migrations |

**Why.** A threat model lets agents reason about cases no rule lists. Every countermeasure in this file traces back to
a row here.

**Rejected alternatives.** "A checklist without a model": new inputs would not be recognized as dangerous.

---

## SEC-02 subprocess rules

**Rule.** An external program is called only through the tool runner of the base (`platform/tools.py`), and each
tool has exactly one wrapper: an adapter of the business module that needs it, behind a port of that module. The
wrapper translates the program's standard language into the tool's (ARC-06): it builds the argument list, hands it to
the runner and parses the output into the program's values; domain, application and entry points
never know that a tool exists, and no other code uses `subprocess`, `os.system` or the like (the program's own
processes, such as a job's, are started by the base). The runner takes the arguments as a list, never `shell=True`,
always with a timeout, the encoding explicit and an environment without secrets. Tools are called by their absolute
path inside the image, never through `PATH`. File paths are passed after `--` or as absolute paths. Structural tests
check where `subprocess` and the runner are used.

A tool has no way of its own to data (ARC-14): its wrapper opens, writes, connects to and imports nothing of a world of
data and holds no path of data; the files a tool reads and writes it gets only from its caller, who has them from a
port of the file gateway. `test_data_worlds.py` checks every wrapper.

A tool opens only local paths, and a file in a remote area (WebDAV, SFTP) has none. So a wrapper takes every file as a
`LocalFile` (`app.kernel.files`), which only the file gateway makes, through its port `ToolFiles`
(`parts.tool_files`), the same way for every area:

- `source(area, path)` gives a file to read for the `with`: a local one as it lies there, a remote one as a private
  copy, which is removed afterward, also after an error, a timeout or a kill.
- `result(area, path, size=…)` gives a path to write to; the file enters the area as one atomic write once the `with`
  ended well, after the area's own checks (rights, name, free space). A tool that fails changes nothing there.
- The copies lie where large intermediate data does (DAT-08), in a folder only the program's user opens. Only files of
  areas go there, never a secret: a tool gets one through its wrapper, never through a file beside the copies.

The type checker refuses any other path, and `test_data_worlds.py` refuses a wrapper that takes a plain path or a
`LocalFile` made elsewhere.

Every wrapper also describes its tool: its name, its path and what the tool says of itself (its version, what this
build can do, and whether the wrapper can work with it). `bootstrap.py` adds every wrapper wired (a module's in `parts.wrappers` of `wiring.py`) to the tool
directory, which each start of the program records with the system profile in the program's documents (`/config/documents/system.tinydb`, DAT-07);
asking the tool and hashing its file are kept in the file cache, so that a start measures only tools that changed
(DAT-18). `status` and the pages Status and About show the directory. A task never knows its tool: the wiring
names the tools of a task to the jobs module, and a job of that task is queued and started only while the directory
says each of them is there and fits.

**Why.** Shell strings and `PATH` lookups are the classic injection points when calling external programs. One
wrapper per tool keeps its arguments, its output format and its quirks in one tested place, so that a tool can be
replaced or updated without touching the business logic. The directory tells before a job starts, not at its first
item, that a tool is missing or another version than the wrapper was written for.

**Rejected alternatives.** "`shell=True` with careful quoting": quoting is the part that goes wrong. "Call the tool
where its result is needed": the calls spread, each with its own timeout and error handling, and a use case can no
longer be tested without the tool. "Mount the remote folder, so that a tool can open it": mounting needs rights the
container does not have (SEC-10), and a server that is away would hang the tool. "Each wrapper copies the file
itself": every module would build the place, the limits and the clean-up again, and the wrapper would reach data on its
own.

**Applies when.** Every external program call.

---

## SEC-03 Paths: `pathlib`, resolved, checked against allowed roots

**Rule.** Only `pathlib`. User-supplied paths are resolved and checked against the allowed roots before use: for
reading `/config`, `/data` and the configured external folders (CTR-13); for writing only `/data` without its
`backups/` and the external folders that are not read-only, so that working data never lands in `/config` or among the
backups (DAT-01, BAK-05).
Linux file names are case-sensitive; the program never assumes otherwise.

**Why.** Path traversal turns a file name into access to any file the container can read.

**Rejected alternatives.** "String checks for `..`": encodings, symlinks and absolute paths get around them.

---

## SEC-04 No `eval`, `exec` or `pickle` on foreign data; parameterized SQL; `tempfile`

**Rule.** No `eval`, `exec` or `pickle` for foreign data. SQL only with parameters. Temporary files only through
`tempfile`.

No cache pickles, not even inside a process (DAT-18). Halo 1, the blade cache, keeps bytes: JSON written by
`files.encode_json`, or bytes as they are; Django's `LocMemCache`, which pickles, is not used. Halo 2, the rack cache, stores through the
program's own `Disk` for diskcache (`SafeJSONDisk`, `platform/cache_disk.py`): it implements all four methods in which
diskcache's `Disk` unpickles (`put`, `get`, `store`, `fetch`) itself and never calls diskcache's; keys are text, bytes
or whole numbers, values raw numbers or JSON. A row with a pickled key or value, or of a mode the program never writes,
is refused before anything is loaded, removed and counted (`cache_refused`). Structural tests (`test_cache.py`) read
the installed diskcache, so that an update which unpickles somewhere else stops the gates, and refuse every other
`Disk`, `JSONDisk`, `FanoutCache` and every use of diskcache outside the rack cache's own files.

**Why.** Each of these is a direct path from input to code execution or data manipulation. Whoever can write a row
into a cache's files would run code in the program through a cache that unpickles (CVE-2025-69872 in diskcache, with
no fixed version).

**Rejected alternatives.** "pickle for internal caches": caches are files, and files can be replaced. "diskcache's
`JSONDisk`": its `get` and `fetch` hand any other row to the `Disk` they extend, which unpickles it.

---

## SEC-05 Secrets in the program: Docker secrets, never built in

**Rule.** A program never has secrets built in: not in code, image, YAML or XML in the repository. It reads them
through the secrets reader (`app.platform`) from Docker secrets: `/run/secrets/<name>`, or the file named in
`<NAME>_FILE`. A plain environment variable is only a fallback, documented as less safe and logged as a warning. The
file for every deployment target (CTR-12) mounts secrets as read-only files under `/run/secrets/<name>`, which works on
every system. Without Swarm a Compose secret is a bind mount with the host file's permissions: the file is readable for
the container's user (`644`) in a folder only its owner opens (`.secrets/`, `700`); `docs/security.md` says so.

One exception: the password of the program's own external database (DAT-13). When the user chooses that database,
the agent asks how the password reaches the program (`db_password_way`, a preference, PRI-09, no recommendation) and
names both sides: the file `db_password` is never shown by `docker inspect`, the stored template or the processes'
environment, but takes a file on the host; the variable `DB_PASSWORD` is one field in the system's interface, as many
programs do it, and is shown there. Both are equal: read from the variable it is no warning; an empty variable counts
as not set, for every secret. The password never stands in the repository: a deployment file leaves the variable's
value to the system's interface (on Unraid a masked field). With plain Docker Compose, whose only place for values is
`.env`, the variable stands there: the template ships the file in `compose.database.yaml`, and for the variable the
agent switches it as its comment says (`${DB_PASSWORD:?...}` for the program's `DB_PASSWORD` and the server's
`POSTGRES_PASSWORD`, the secret removed); `.env` is then `chmod 600`. `DB_PASSWORD` is the only secret `.env` may hold.

A file `.env` beside `compose.yaml` holds only harmless values: where the volumes are, address and port, the time zone,
the parts of a database connection, its password only as the exception above (DAT-13). Every variable it may hold is
listed in `config/build/environment.toml` with its help, type and default; `.env.example` shows the same list,
`compose.yaml` runs without `.env` (`${NAME:-default}`), and `.env` is in `.gitignore` and `.dockerignore`. Structural
tests compare the Compose files, `.env.example` and the list, refuse a name that sounds like a secret (`PASS`, `SECRET`,
`TOKEN`, `KEY` …) and a value that looks like one, except `DB_PASSWORD` (listed as a password without a default,
required in Compose as `${DB_PASSWORD:?...}`), refuse `env_file:`, and check a local `.env` by the same rules. A value
reaches Compose only, never the container as a file.

Secrets the program itself keeps in the database (connection tokens, webhook secrets, two-factor secrets, or a user's
credentials for an external service) are never stored in clear text and never encrypted with a copy of a module's own:
every module uses `Sealer` (`app.platform.sealed`, wired through `parts.sealer("<purpose>")`, in `wiring.py` for the program's own modules). It
derives a separate key per named purpose from the program's secret key (`web_secret_key` or `/config/web/secret_key`,
SEC-08) with HMAC-SHA256 and encrypts with AES-256-GCM bound to the secret's owner as associated data, so that a sealed
value copied to another row or another purpose does not open. Both text (`seal`/`open`) and raw bytes
(`seal_bytes`/`open_bytes`) are supported. After a restore without that key (`web.backup_key` off), `open` and
`open_bytes` return `None`: the caller treats the secret as absent and logs its own warning event. Every decrypted
secret is registered with the log's `SecretRegistry` (LOG-11) before use. A structural test keeps symmetric encryption
(AES-GCM and other ciphers) in `app.platform.sealed` and backup archive encryption (`app.platform.encryption`, BAK-07)
only.

A user's own credentials at another service have one place, the building block `user-secrets` (module `vault`): what a
user may store is a need in `vault.needs` of `app_config.yaml`, with the texts `user_secrets.name.<need>` and
`user_secrets.purpose.<need>`; the user stores, replaces and removes it on the page "My access data", and nobody else
lists or changes it, administrators neither; only the terminal names a user. A module opens it with
`parts.vault.open(requester, "<need>")`, which gives the entry of the user the function runs for and of nobody else. A
secret every user shares is a connection (UI-20), never an entry of one user that others use.

**Why.** Environment variables appear in `docker inspect`, process listings and crash reports; files under
`/run/secrets` do not. One tested `Sealer` in the platform keeps key derivation, fresh nonces and owner binding uniform
across every module.

**Rejected alternatives.** "Secrets in YAML": they would be committed sooner or later. "An administrator enters the users'
passwords": then two people know each of them. "Environment variables by
default": too visible. "The database password only as a file": many self-hosted programs take it as a variable, and
for a database in the same host's network the user may weigh the extra file higher than the visibility. "A module
encrypts its own column with AES-GCM or Fernet": each copy invents its own key derivation or nonce handling or omits
owner binding, duplicating what `app.platform.sealed` already tests.

**Applies when.** Every secret the program needs (database passwords, API tokens, notification URLs, backup password,
the key that signs the backups, the secrets of connections to other services, UI-20, and every secret a module keeps
encrypted in the database).

---

## SEC-06 The agent's secrets folder `.secrets/`

**Rule.** If the agent must store passwords, tokens, keys or similar for its work, then only in `.secrets/` in the
project root:

- ignored by Git (the security gate checks it with `git check-ignore`), never on GitHub,
- never in the image or the build context (`.dockerignore`), never in `records/` or logs,
- files readable only by the user (mode 0600),
- the agent tells the user what is stored there, and code and documentation refer only to paths.

Local Compose tests may read Docker secrets from it. The template brings the ignore entries; the folder is created
only when needed. At the end, FIN-08 decides what happens to each entry.

**Why.** Agents need credentials for real work (a test database, a registry token). One known, protected place keeps
them out of everything that gets shared.

**Rejected alternatives.** "Ask the user for the secret every time": impractical across sessions. "Store them in the
environment of the shell": invisible to the user and lost with the session.

**Applies when.** Whenever the agent handles a secret.

---

## SEC-07 Network access, reverse proxy, HTTPS: recommended, user decides

**Rule.** The assistant asks `network_access` (this machine only, home network,
internet; a preference without recommendation, PRI-09), `reverse_proxy` and `https` (PLN-05; expert questions). It
explicitly recommends a reverse proxy and HTTPS for anything beyond "this machine only"; the user decides. If the user
declines, the assistant names the consequences openly (for example passwords traveling in clear text across the
network) and records an ADR. The program supports:

- proxy headers only from trusted proxies: `web.trusted_proxies` lists their addresses and networks (no host name,
  no `*`); only a request from one of them names the client (`X-Forwarded-For`, the rightmost address that is not
  trusted) and HTTPS (`X-Forwarded-Proto`), through Granian's proxy wrappers for the web and for MCP; nothing else of
  a proxy is read, and a request from another address with these headers keeps its own and is logged once
  (`proxy_not_trusted`); the agent sets the proxy's address or Docker network, never the whole home network,
- secure cookies when served over HTTPS: every cookie of an answer over HTTPS, directly or from a trusted proxy, is
  `Secure`, decided per request,
- a list of allowed host names,
- an optional path of a host name the proxy shares with other programs (`web.base_path`, for example `/aquarium`):
  the proxy passes the path on as it came, the program moves it into the request's script name and names every
  address with it (pages, redirects, `next`, static files, the app's page and its service worker, the manifest, the
  API's `Location`, the OpenAPI document's server, MCP and the metadata of OAuth); the build names no path, so one
  image serves every path; directly at the container the program answers without the path; the cookies below the
  path hold for that path only; with access from outside the proxy also sends the metadata of OAuth at the root of
  the host with the path behind (RFC 8414, RFC 9728).

When a browser reached the program over HTTPS but the program saw plain HTTP, the status page tells administrators
that the proxy is not trusted. The process environment never reaches a request: Granian copies it into each WSGI
environ, the program removes it before Django sees the request, so secrets given as variables (SEC-05) stay out of
`request.META`.

With the block `external-access`, HTTPS is a precondition for access from outside: tokens and client secrets travel
in every call. When the program is reached without HTTPS and without a trusted proxy that reports it, it warns in the
log, on the status page and on the pages of the accesses, and the assistant names this consequence when the user
declines HTTPS.

Everything follows the conventions of the chosen deployment target.

**Why.** Most self-hosted programs end up reachable from more than one machine. Encryption and a proxy in front are
the standard protection; making them the explicit recommendation prevents silent exposure.

**Rejected alternatives.** "HTTPS inside the program": certificates are better handled by the reverse proxy that most
NAS systems already provide. "Trust a number of proxies": any device of the home network could then name an address
of its own and pass the sign-in throttle; only addresses say who the proxy is. "Django's `SECURE_PROXY_SSL_HEADER`":
Django believes the header from any machine; the proxy wrapper takes it only from a trusted proxy. "A setting for
secure cookies": it would lock out the browser that opens the program directly over plain HTTP in the home network.
"Granian's `--url-path-prefix`": it cuts the prefix's length off every path, also off `/health` at the container.
"The path in the build": every path would need an image of its own. "The path from `X-Forwarded-Prefix`": every proxy
would need a line more, and the program two ways to test.
"Forbid access beyond localhost": users would work around it. "Refuse bearer tokens without HTTPS": a home network
without certificates would lose the access the user chose; the warning keeps the decision with the user.

---

## SEC-08 Web protections

**Rule.**

| Danger | Measure |
| --- | --- |
| Debug mode | hard off outside development mode, checked by a test |
| Reachable on the network | authentication always on in the container (UI-02) |
| DNS rebinding | host header whitelist |
| XSS | autoescaping, never `safe` on user data, precompiled Vue templates, CSP `'self'` only (`worker-src` and `manifest-src` named too, for the service worker and the manifest of `installable-app`), no inline scripts, no inline styles but two fixed ones allowed by their SHA-256 (Number-Flow's stylesheet in a figure's shadow DOM, the style element of BootstrapVueNext's autocomplete; a test computes both from the packages) and, on the app's page, style elements with the nonce of that answer (CodeMirror's base theme; the page names it in a `<meta>`, the service worker asks the server first), never style attributes, no `unsafe-eval`, no `data:` addresses; every tool of the package works under it (STK-04): Vite inlines no asset, Zod runs `jitless`, a library's `data:` icons are replaced by files, ECharts draws with its canvas renderer and tooltips into the canvas, `logview` shows a tool's colors as classes |
| CSRF | a token for every state-changing request, else 403; the Vue app sends it as a header; a call with a bearer token (block `external-access`) carries no cookie that a foreign page could use, so it is judged by the token and needs none (UI-18) |
| Cross-origin calls | none: the app, the API and the Django pages share one origin; no CORS headers (STK-07) |
| Path traversal | `pathlib` plus root check (SEC-03) |
| Secret key | from a Docker secret if provided (a short one is refused); otherwise generated at first start on `/config`, readable only by the program's user and group (SEC-10); in backups only if the user chose so (`backup_key`, PLN-05) |
| Large and slow uploads | the Steward takes at most 8 MiB of a body in memory and answers a larger one `413` at once (CTR-15); a custom WSGI middleware refuses a body above `web.max_request_bytes` with `413` and one without a length (`chunked`) with `411` before Django reads it, both at most 8 MiB; Django's limits on top; files come only through the module `transfer` (STK-02), in pieces of at most `transfer.chunk_mb` (at most 8 MiB), each for a purpose with its own rights, size limit (`transfer.max_upload_gb`) and a check of the free space; the documentation recommends a buffering reverse proxy, because a slow body holds a thread |
| Server information | no response header names a version (Granian's own error responses say `server: granian`, without version) |
| Missing headers | `X-Content-Type-Options`, `frame-ancestors 'none'`, `Referrer-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` for pages and API answers (hashed static files: `immutable`, UI-10; the icon, the service worker and the manifest: `no-cache` with `ETag`) |
| Offline copies | the service worker of `installable-app` keeps only the app's shell; API answers, the sign-in and the error pages never go into a cache, so signing out leaves no data in the browser (UI-05) |
| API documentation | Swagger UI only inside the Vue app's administration page, read-only in operation (UI-18) |

The shared protections live in one tested module (host check, content security policy, secret key, sign-in
throttle, body limit); the rest is Django's middleware and Django's content security policy, configured and tested.

**Why.** These are the attacks every web application faces; each has a known, testable defense.

**Rejected alternatives.** "Rely on the framework defaults": they cover only part of the list. "django-csp or
django-cors-headers": Django's own policy covers the first, and the second opens what one origin keeps closed
(STK-07).
---

## SEC-09 Passwords, sessions, sign-in throttling, two-factor sign-in

**Rule.**

- **Passwords** only as salted hashes (Django's hashers, scrypt first), never stored or logged in clear text, and never
  an argument on the command line: the CLI asks for them without echo, twice, or reads one line of standard input; the
  API takes them only in the body of a `POST` (UI-18); the Vue app keeps them only in the form field. Accounts are
  managed only with the catalog commands `dir user`, `new user`, `edit user`, `edit password`, `del user` and their roles
with `dir`, `type`, `new`, `edit`, `ren` and `del role` (UI-04), never past them;
  the sign-in and setup islands send passwords only to Django's sign-in endpoints of the API (UI-03).
  In the web interface and the API, a command marked `reauthenticate` (account, role and two-factor commands) runs only after
  the account typed its own password again, valid for five minutes in that session; for one's own password that is the
  old one. The terminal counts as an administrator and needs no confirmation; what needs an account of its own (one's
  own password without a name, setting up one's own second factor) is refused there with the command that names the
  account. The last administrator is never deleted and never loses `admin`; no account changes its own role; a role
  that accounts or accesses from outside still have is never deleted, and a renamed role takes its accesses along. A
  deleted user name is retired in `web_retired_account` in the same transaction as the deletion and is never given to a
  new account (`account_name_retired`), so that no new person can inherit old rows or audit entries tied to that name;
  after deletion `del user` runs every module's registered `AccountCleanup` (DAT-03), names them in its report and
  shows one still due in `status` until it ran. A
  changed role counts from the account's next request on, without signing it out. A new password signs out every
  other session of that account.
  Password and two-factor commands are never MCP tools (MCP-02).
- **Accesses from outside** (block `external-access`, UI-18): personal access tokens and OAuth clients, created with
  catalog commands in the CLI, the Vue app and the API, never through an access from outside or MCP; an MCP
  connection only by its user's consent on the consent island (UI-03), which asks for the signed-in user's password like
  creating. Every user creates, lists and revokes their own, each with a role within their own; administrators list and
  revoke those of every user; only the terminal, which has no user of its own, creates one for a user it names. Creating
  and deleting an access is marked `reauthenticate`. A token, a client secret and a refresh token are stored only as
  their hash, the token shown once at creation and never again, also not to administrators; a list shows name, role,
  user, created, last used and expiry. Deleting a user revokes their accesses; an access never outlives its user. An MCP
  client comes over the network only as an administrator allows with `mcp.client_ids` and `mcp.open_registration`, which
  no agent changes (MCP-05); a code or refresh token gives a token only while its user's connection works.
- **Sessions:** Django's sessions in the core database, read from the container's rack cache (`cached_db`,
  DAT-18): signing out counts at once in every worker, and a session the program ends in the database (a new password,
  also from the command line) raises the counter `sessions`, so that no cached copy outlives it. The cache gets a
  session only after the commit of the transaction that wrote or read it; signing out leaves a short mark there, which
  a worker that read the session just before the commit never replaces.
  Cookies with `HttpOnly` and `SameSite=Lax`, plus `Secure` with HTTPS, at most 24 hours. Signing out answers `Clear-Site-Data: "cache"`, so that the browser keeps no page of the
  program; a session the program ends (a new password, a deleted account) keeps only its reason, which the API's
  `401` names (UI-03).
- **Sign-in throttle:** failed sign-ins, password confirmations and second factors are slowed down with growing waits
  per client address; the state lives in the core database (it holds across restarts and processes, ARC-01),
  never in memory. Wrong bearer tokens and client secrets count the same way.
- **Two-factor sign-in** (`two_factor`, PLN-05; block `two-factor`): if the user chooses it, TOTP after RFC 6238,
  implemented with the standard library (`hmac`), recovery codes, the setup QR code as SVG rendered on the server with
  `segno`; a code counts one step early or late and never twice; switched on per account in the Vue app, enforceable
  for administrators by `web.two_factor_admins` (off by default), in which case an administrator without one sets it
  up on the sign-in page before any session exists; the second step is on the sign-in island (UI-03), and the
  right password does not reset the throttle's count of wrong codes. The secret lives only in the core database, encrypted through `Sealer` (`app.platform.sealed`, purpose `"two-factor"`, SEC-05) with a key derived from the secret key and bound to the account's name, never in the log;
  after a restore without that key it cannot be decrypted, the second factor counts as off and the account sets it up
  again. Recovery codes are stored only as their SHA-256; each works once. The terminal and administrators switch off
  another account's second factor when its device is lost.

**Why.** Hashes protect passwords even if `/config` leaks; a throttle in the database makes online guessing impractical
for every process; a second factor protects programs that are reachable through a reverse proxy.

**Rejected alternatives.** "Fast hashes (SHA-256)": built for speed, which helps attackers; a random token of full
length is the exception, its SHA-256 is enough, as for the recovery codes. "Tokens in clear text in the database":
whoever reads `/config` or a backup could act as every access. "Only administrators create accesses": every user
would need one for each script (UI-18). "Account lockout": lets
anyone lock out the owner. "A throttle in memory": each process would count on its own, and a restart would reset it.
"django-two-factor-auth or allauth": a second account system next to Django's accounts and the catalog commands
(STK-07).

**Applies when.** Always; two-factor sign-in when the user chooses it; accesses from outside with the block
`external-access`.
---

## SEC-10 Container hardening

**Rule.** The image runs as a non-root user and works with any user ID (as Unraid, TrueNAS and Synology assign them);
the root file system is read-only, user data only on volumes; the base image is pinned by digest (CTR-02); all
capabilities are dropped and `no-new-privileges` is set; ports are published locally by default
(`127.0.0.1:8080:8080`); `.dockerignore` keeps everything else out; there are no secrets in the image; `TZ` sets the
time zone.

**Why.** A container is a boundary only if it is configured as one. Each item removes a common way to escalate or
leak.

**Rejected alternatives.** "Run as root for compatibility": the NAS systems assign user IDs precisely to avoid that.
"A writable file system": it hides writes to the program directory and grows the attack surface.

---

## SEC-11 GitHub workflows pinned by commit SHA, minimal permissions

**Rule.** Every workflow sets top-level `permissions: {}` and grants only the minimal permissions each job needs.
Third-party actions are pinned by full commit SHA (not by tag); every `actions/checkout` sets
`persist-credentials: false`; pull-request workflows declare `concurrency` with cancellation of superseded runs; every
job sets an explicit `timeout-minutes`; external or context values reach `run:` shell scripts only through `env:`,
never interpolated directly inside the script; and the job that creates the release and moves its image tags, the one
with `contents: write`, runs no code of the repository. The job that builds the images runs the tag's own code, the
code that is published anyway, with `packages: write` only, and pushes each architecture's image by digest without a
tag. Workflows and Dependabot's settings are checked locally by `actionlint`, `zizmor` and structural tests
(QUA-14).

**Why.** Tags can be moved to malicious code; SHAs cannot. Minimal permissions, disabled checkout credentials, `env:`
parameter passing, timeouts and isolated publishing jobs block token leaks, script injection and runaway runners.

**Rejected alternatives.** "Pin by major version tag": convenient, and exactly how compromised actions spread.
"Workflow-wide write permissions": every step, including third-party actions and untrusted test code, would inherit
them.

**Applies when.** Every workflow.

---

## SEC-12 Pre-commit hooks, gitleaks, secret scanning with push protection

**Rule.** Every commit runs ruff, formatting, mypy and gitleaks through pre-commit, as part of the fast gate (QUA-14).
On GitHub, secret scanning with push protection is switched on (with the user's permission) where the repository's
plan offers it; for private repositories it is a paid feature, and the report names the gap otherwise.

**Why.** A secret caught before the commit never reaches the history. Push protection catches what slips through
locally.

**Rejected alternatives.** "Scan only in the CI": by then the secret is in the history.

**Applies when.** Always; push protection for repositories on GitHub.

---

## SEC-13 Security gate with evidence in `docs/security.md`

**Rule.** The security gate is part of the verify and full gates: ruff `S` rules, pip-audit (and the npm audit for
frontend blocks), gitleaks over the history, `git check-ignore .secrets/`, and the agent walks through the threat model
(SEC-01) row by row and proves every countermeasure with the code location. The evidence is in `docs/security.md`. An
advisory the npm audit reports passes only as an exception in `config/build/audit_exceptions.toml`: low, or moderate in
a package only development and build use (`npm audit --omit=dev` does not report it, and it is none of the build
packages whose own code goes into the browser's files, such as Vite's helpers or the service worker's Workbox modules;
the gate checks both), without a fixed version the depending packages accept, in a package that never runs on input from
outside, with its reason and a review date, and as a row in `docs/security.md`; above that, after the review date or
once no longer reported, it stops the gate. An advisory with a fixed version the depending packages accept is never an
exception, in npm or Python: the package is updated at once, without the waiting time (CTR-05, REL-02).

pip-audit checks every package of `uv.lock` (`scripts/python_audit.py`). An advisory of a Python package passes only
as a `[[python_exception]]` in the same file: no fixed version exists, the program never takes the affected path, and
a test of this repository proves it (`guard`), with the advisory's ID or an alias, the package, its reason and a review
date, and as a row in `docs/security.md`. The audit fails on every other advisory, after the review date, when the test
is missing or the package differs, and on an entry pip-audit no longer reports. The template's one entry is diskcache's
CVE-2025-69872, guarded by the tests of `SafeJSONDisk` (SEC-04).

**Why.** Tools find known patterns; walking the threat model finds the gaps between them. Evidence with code locations
makes the result checkable.

**Rejected alternatives.** "Tools only": they cannot know the program's own threat model. "Only low ones": a
moderate advisory in a linter or a build tool would stop the gate until its maintainers move to a new major version,
though nothing of it reaches the image or the browser; forcing that version with `overrides` breaks the tool instead. A lower `--audit-level`
or `npm audit fix --force` against an advisory without a fix: the first hides every new advisory of that level, the
second downgrades packages to old major versions. "Drop a Python package with an advisory that has no fix": diskcache
is the tool of the rack cache (STK-02); a guard that keeps the program off the affected path, proved by a test, is
safer than a cache of its own.

**Applies when.** Verify and full gates: milestones, releases, the closing milestone.
