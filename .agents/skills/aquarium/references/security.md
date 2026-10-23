# Security (SEC)

Everything that comes from outside is hostile until it is checked. The rules derive from this threat model, so that
agents can recognise new cases too. Load this file throughout the build and for every security gate.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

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
| Supply chain | manipulated binaries or packages | pinned versions, SHA-256 at build, offline build from the toolchain, pip-audit |
| Own errors | half-written files | atomic writes, backup before migrations |

**Why.** A threat model lets agents reason about cases no rule lists. Every countermeasure in this file traces back to
a row here.

**Rejected alternatives.** "A checklist without a model": new inputs would not be recognised as dangerous.

**Applies when.** Always.

---

## SEC-02 subprocess rules

**Rule.** Arguments as a list, never `shell=True`, always a timeout, encoding explicit. Tools are called by their
absolute path inside the image, never through `PATH`. File paths are passed after `--` or as absolute paths.

**Why.** Shell strings and `PATH` lookups are the classic injection points when calling external programs.

**Rejected alternatives.** "`shell=True` with careful quoting": quoting is the part that goes wrong.

**Applies when.** Every external program call (`tool-adapter` block).

---

## SEC-03 Paths: `pathlib`, resolved, checked against allowed roots

**Rule.** Only `pathlib`. User-supplied paths are resolved and checked against the allowed roots (`/data`, `/backups`
and the paths for processed data configured in YAML, CTR-13) before use. Linux file names are case-sensitive; the
program never assumes otherwise.

**Why.** Path traversal turns a file name into access to any file the container can read.

**Rejected alternatives.** "String checks for `..`": encodings, symlinks and absolute paths get around them.

**Applies when.** Always.

---

## SEC-04 No `eval`, `exec` or `pickle` on foreign data; parameterised SQL; `tempfile`

**Rule.** No `eval`, `exec` or `pickle` for foreign data. SQL only with parameters. Temporary files only through
`tempfile`.

**Why.** Each of these is a direct path from input to code execution or data manipulation.

**Rejected alternatives.** "pickle for internal caches": caches are files, and files can be replaced.

**Applies when.** Always.

---

## SEC-05 Secrets in the program: Docker secrets, never built in

**Rule.** A program never has secrets built in: not in code, image, YAML or XML in the repository. It reads them
through the secrets reader (`app.platform`) from Docker secrets: `/run/secrets/<name>`, or the file named in
`<NAME>_FILE`. A plain environment variable is only a fallback, documented as less safe. The templates for Compose,
Unraid and TrueNAS mount secrets as read-only files under `/run/secrets/<name>`, which works on every deployment
target.

**Why.** Environment variables appear in `docker inspect`, process listings and crash reports; files under
`/run/secrets` do not.

**Rejected alternatives.** "Secrets in YAML": they would be committed sooner or later. "Environment variables by
default": too visible.

**Applies when.** Every secret the program needs (database passwords, API tokens, notification URLs, backup password).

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

**Rule.** For programs with a web interface the assistant asks `network_access` (this machine only, home network,
internet; a preference without recommendation, PRI-09), `reverse_proxy` and `https` (PLN-05; expert questions). It
explicitly recommends a reverse proxy and HTTPS for anything beyond "this machine only"; the user decides. If the user
declines, the assistant names the consequences openly (for example passwords travelling in clear text across the
network) and records an ADR. The program supports:

- proxy headers from a configured number of trusted proxies,
- secure cookies when served over HTTPS,
- a list of allowed host names,
- an optional URL subpath.

Everything follows the conventions of the chosen deployment target.

**Why.** Most self-hosted programs end up reachable from more than one machine. Encryption and a proxy in front are
the standard protection; making them the explicit recommendation prevents silent exposure.

**Rejected alternatives.** "HTTPS inside the program": certificates are better handled by the reverse proxy that most
NAS systems already provide. "Forbid access beyond localhost": users would work around it.

**Applies when.** Programs with a web interface.

---

## SEC-08 Web protections

**Rule.**

| Danger | Measure |
| --- | --- |
| Debug mode (the Werkzeug debugger allows code execution) | hard off, checked by a test |
| Reachable on the network | authentication always on in the container (UI-02) |
| DNS rebinding | host header whitelist |
| XSS | autoescaping, never `safe` on user data, CSP `'self'` only, no inline scripts |
| CSRF | a token for every state-changing request |
| Path traversal | `safe_join` plus root check |
| Secret key | from a Docker secret if provided (a short one is refused); otherwise generated at first start on `/data`, readable only by the program's user and group (any user ID in group 0, SEC-10); in backups only if the user chose so (`backup_key`, PLN-05) |
| Large uploads | the WSGI server's request body limit from YAML, so that a large body is refused before it is read; `MAX_CONTENT_LENGTH` (or Django's limits) on top |
| Missing headers | `X-Content-Type-Options`, `frame-ancestors 'none'`, `Referrer-Policy` |

The protections both frameworks share live in one tested module of the `web` block (host check, content security
policy, secret key, login throttle); Flask adds the rest in its `security.py`, Django through its middleware,
configured and tested.

**Why.** These are the attacks every web application faces; each has a known, testable defence.

**Rejected alternatives.** "Rely on the framework defaults": Flask's defaults cover only part of the list.

**Applies when.** Programs with a web interface.

---

## SEC-09 Passwords, sessions, login throttling

**Rule.** Passwords only as salted hashes (scrypt through Werkzeug in Flask, Django's hashers in Django), never stored
or logged in clear text, and never an argument on the command line, where shell history and process lists keep them:
the CLI asks for them without echo, twice, or reads one line of standard input. Session cookies with `HttpOnly` and
`SameSite=Lax`, plus `Secure` with HTTPS. Failed logins are slowed down with growing waits.

**Why.** Hashes protect passwords even if `/data` leaks; throttling makes online guessing impractical.

**Rejected alternatives.** "Fast hashes (SHA-256)": built for speed, which helps attackers. "Account lockout": lets
anyone lock out the owner of a single-user program.

**Applies when.** Programs with a web interface.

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

**Applies when.** Always.

---

## SEC-11 GitHub workflows pinned by commit SHA, minimal permissions

**Rule.** Third-party actions are pinned by commit SHA, not by tag. Every workflow declares only the `permissions:` it
needs.

**Why.** Tags can be moved to malicious code; SHAs cannot. Minimal permissions limit what a compromised step can do.

**Rejected alternatives.** "Pin by major version tag": convenient, and exactly how compromised actions spread.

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

**Rule.** The security gate is part of the full gates: ruff `S` rules, pip-audit (and the npm audit for frontend
blocks), gitleaks over the history, `git check-ignore .secrets/`, and the agent walks through the threat model
(SEC-01) row by row and proves every countermeasure with the code location. The evidence is in `docs/security.md`.

**Why.** Tools find known patterns; walking the threat model finds the gaps between them. Evidence with code locations
makes the result checkable.

**Rejected alternatives.** "Tools only": they cannot know the program's own threat model.

**Applies when.** Full gates: milestones, releases, the closing milestone.
