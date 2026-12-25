---
name: aquarium-security
description: "Keeping an Aquarium program and its data safe: the threat model (input to a sink), built-in protections and how modules use them (tool runner, file gateway, outgoing, transfer, secrets reader, Sealer, catalog rights), secrets of agent and program, rights checked on the server, web protections, reverse proxy, HTTPS, supply chain, audit advisories, security gate (docs/security.md), security review of a change, dangerous commands (delete, rewrite history, publish). Use when: a change touches input from outside, files, tools, the network, secrets, accounts, roles or rights, a page or API address, a dependency, a workflow or the container; a security check or audit fails; reviewing a change for security; about to delete, reset, force-push or publish. Not for: where data lives and backup encryption (aquarium-data), a command's use case (aquarium-backend), outside access and MCP (aquarium-external-access), the image (aquarium-container), packages and Dependabot (aquarium-stack), a milestone review (aquarium-review)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-security

Keeping the program, its data and its users safe. Three things matter most:

1. **Everything from outside is hostile until it is checked.** The threat model (SEC-01) names every kind of input,
   its danger and its countermeasure; `docs/security.md` proves each countermeasure with a code location and a test.
   A new input gets its row before the step is done.
2. **Use the program's protections, never a second one.** Tools run through the tool runner, files go through the file
   gateway, calls through `outgoing`, uploads through `transfer`, secrets through the secrets reader and `Sealer`,
   rights through the catalog. A way around one of them is the vulnerability, however careful it looks.
3. **Nothing irreversible without the user.** Deleting data, rewriting history, force-pushing, publishing: the agent
   says what will be lost, offers the narrow alternative and waits for a yes (§9).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The command and its use case are in `aquarium-backend`; where data lives in
`aquarium-data`; accesses from outside and MCP in `aquarium-external-access`.

## 1. When a change touches security

| The change | Check | Section |
| --- | --- | --- |
| reads a file, a path, an upload, a setting, a tool's output, a webhook, an answer of a service | trace the value to every sink; size, time and format limits | §3, [guide-threats.md](references/guide-threats.md) |
| calls an external program | one wrapper behind a port, through the tool runner (SEC-02) | §3 |
| needs a password, token, key or URL with credentials | where it comes from, where it is kept, where it must never appear | §4, [guide-secrets.md](references/guide-secrets.md) |
| adds or changes a command, a page, an API address | level, grant, owner check, `reauthenticate`, CSRF, audit | §5, [guide-access.md](references/guide-access.md) |
| touches hosts, proxies, cookies, headers, the CSP | the settings the user chose; never a looser default | §6 |
| adds a package, a tool, a workflow, an image | pins, waiting time, audit, licenses | §7 |
| milestone end, release, closing | the security gate and the walk through the threat model | §8 |
| deletes, resets, force-pushes, prunes, publishes | ask first, with what is lost | §9 |
| reviews a change for security | trace, try to disprove, report with evidence | §10, [guide-review.md](references/guide-review.md) |

## 2. The protections the program has

Each danger has one place in the template. A module uses it; it never builds its own.

| Danger | The one place | What a module does |
| --- | --- | --- |
| a tool reads a name as an option, a shell runs a string | `platform/tools.py` (`ToolRunner`): list arguments, absolute tool path, timeout, environment without secrets | one wrapper per tool in its adapters, `--` or absolute paths before file names; files as `LocalFile` from `ToolFiles` (SEC-02) |
| path traversal, symbolic links, writing into `/config` or the backups | the file gateway (`platform/gateways/file_gateway/`, `safe_walk.py`) | gets a `FileArea` through its port (SEC-03, DAT-01) |
| a call into the home network, a redirect elsewhere, a token in a log line | `platform/outgoing.py` (`Outgoing`) and its bridges | declares its need, calls through `Outgoing` (UI-20) |
| huge or endless uploads, a file for the wrong user | `transfer` with an `UploadPurpose` and the body limits | registers a purpose with rights, size and endings (UI-19) |
| a secret in the image, the repository, `docker inspect` | `platform/secrets.py` (`SecretsReader`) | reads it in `wiring.py` by name, `parts.secrets.read(...)` (SEC-05) |
| a secret in clear text in the database | `platform/sealed.py` (`Sealer`, per purpose and owner) | `parts.sealer("<purpose>")` in `wiring.py` (SEC-05) |
| a secret in the log, the audit, an event | `SecretRegistry` and the log's `SecretFilter`; `Kind.SECRET` arguments masked | registers every secret it opens (LOG-11) |
| a call by someone who may not | the catalog (`Level`, `Grant`, `reauthenticate`), the `Requester`, the middleware | sets the flags; checks owners in the use case (§5) |
| XSS, CSRF, host header, framing, sniffing | `entrypoints/web/protection.py`, Django's middleware, the CSP | renders text by interpolation, changes by `POST` with the token |
| guessing passwords and codes | `LoginThrottle` in the core database | nothing; never a second counter |
| pickled caches, `eval`, YAML objects, XML entities | Halo's JSON caches, `read_yaml`, defusedxml (SEC-04, FMT) | uses the loaders; never `pickle`, `eval`, `yaml.load` |
| half-written files, migrations that fail | atomic writes, a backup before migrations | writes through `ConfigFiles` or the file gateway |

## 3. Foreign input, from entry to sink

For every value from outside, follow it from where it enters to every place it is used (a sink), and name the
defense at each sink. Validation at the entry is not enough: a value checked as a name can still break a path, a tool
call or a log line.

| Sink | Defense here |
| --- | --- |
| a path | the file gateway resolves it inside its area and never follows a link; never `open()` or `Path` on working data |
| a tool's arguments | a list through the runner, `--` before paths or an absolute path; never `shell=True`, never `os.system` |
| SQL | the ORM or SQLAlchemy with bound parameters; `.raw()` and `text()` only with parameters, never an f-string |
| HTML | Django's autoescaping, Vue's interpolation; never `mark_safe`, `|safe`, `format_html` with user data, `v-html` |
| a redirect | an address of the program only (`next_page` of the sign-in, `router.push({ name })`), never a URL from the request |
| a call to a service | `Outgoing` keeps it on the connection's host (§2); never a URL the user typed as the whole address |
| the log, the terminal | `log.escaped` and the CLI's output escape control characters; a value goes into a field, never into the message |
| a parser | `read_yaml` (`safe_load`), defusedxml with `forbid_dtd`, `files.decode_json`, `csv` with a size limit; never `pickle` |
| memory and time | the body limit, `transfer`'s size, the tool timeout, `Outgoing`'s answer limit, paging for lists |

An adapter translates a tool's output or a service's answer into a domain value and treats anything it does not
recognize as an error (`AdapterError("tool_output_invalid", …)`), never as a default. Walk-through for a new module:
[guide-threats.md](references/guide-threats.md).

## 4. Secrets

| Whose | Where it lives | Never |
| --- | --- | --- |
| the agent's (a test database's password, a registry token) | `.secrets/` in the project root, mode 0600, ignored by Git and the build; the user is told what is stored (SEC-06) | in code, `records/`, the chat's summary, a commit, the shell history |
| the program's, set by the user | a Docker secret `/run/secrets/<name>` or the file in `<NAME>_FILE`, read through `SecretsReader` (SEC-05) | in code, the image, `settings.xml`, `app_config.yaml`, `.env`, `compose.yaml` |
| a user's own, for another service | the block `user-secrets`: a need in `vault.needs`, opened with `parts.vault.open(requester, …)` for the user the function runs for (SEC-05) | in a table of the module's own, seen or entered by someone else, kept after its use |
| the program's, kept in its database | sealed through `Sealer` for a purpose and an owner; opened only when used, then registered for masking | in clear text, with a cipher of the module's own, in an export, a list or a result |
| typed by a person | a `Kind.SECRET` argument (asked without echo), the body of a `POST`, the form field | on the command line, in a URL, in a `GET`, in a log line or an error |

- **Only `DB_PASSWORD`** may stand in `.env`, and only when the user chose the variable (SEC-05); every other secret is
  a file.
- **Test data that looks like a secret** (a PEM header, a token) is built from parts in the test, so that gitleaks
  needs no exception; a real secret never goes into a test.
- **A secret that reached a commit is burned:** tell the user at once, have it replaced (rotated) at its service, then
  discuss the history; rewriting it is the user's decision and never a force-push of the agent (§9).

Adding a secret, sealing one, masking, tests: [guide-secrets.md](references/guide-secrets.md).

## 5. Who may do what

Authentication is the template's: the middleware lets nothing but `PUBLIC` through without a sign-in. The agent's work
is authorization, for every command it adds, on the server.

1. **Level:** `read` shows, `operate` runs the program's work, `admin` changes the program and other people's things.
   Choose the lowest that fits; a fixed role grants by level, a custom role by its list of commands.
2. **Grant:** `ROLE` (the role decides), `OWN` (every account for itself; the use case lets only administrators reach
   other accounts), `MANAGE` (accounts and roles, the fixed role `admin` only).
3. **Owner:** a command on records that belong to someone takes `requester=True`, and the use case checks before it
   reads or changes anything: `if not requester.admin and record.owner != requester.account: raise NotAllowedError(…)`.
   A list of private records shows only the requester's own. An ID from the client is looked up and checked, never
   trusted (IDOR).
4. **Confirmation:** a command on accounts, roles, passwords or the second factor is `reauthenticate`; one that deletes
   or overwrites is `deletes_data` with `confirm` (CLI-07).
5. **The interface only hides,** the server refuses: `may(grants, …)` in the Vue app saves a click, the catalog and the
   use case decide.
6. **Every change is audited** (LOG-14): `changes_data` and `deletes_data` put it into the audit log with the way and
   the account; secret arguments are masked there.

Decision table and examples: [guide-access.md](references/guide-access.md).

## 6. Web, network, proxy

- **The user decides the exposure** (SEC-07): the agent asks `network_access`, then recommends a reverse proxy and
  HTTPS for anything beyond this machine; a "no" is recorded as an ADR with its consequences.
- **The agent sets what the answer needs:** the proxy's address or Docker network in `web.trusted_proxies` (never the
  home network, never `*`), the host names in `web.allowed_hosts`, the path in `web.base_path` when the proxy shares a
  host name. The port stays on `127.0.0.1` until the user chose more.
- **What stays fixed:** debug mode off, authentication on, CSRF on every change, the CSP without `unsafe-inline`,
  `unsafe-eval` or `data:`, one origin without CORS, no version in a header (SEC-08). A library that needs more is
  replaced or wrapped (STK-04), never allowed by loosening the policy.
- **A new page or API address** is behind the sign-in by default; it joins `PUBLIC` only with a reason a reviewer
  accepts (a health check, the sign-in itself). A change is `POST` (or `DELETE`) with the CSRF token, never `GET`.

## 7. Supply chain

- **Every file the build installs is pinned with its checksum** (`uv.lock`, `package-lock.json`, `targets.toml`); new
  versions wait five days; npm runs no install scripts; only the stage `fetch` reaches the network. A package is added
  as `aquarium-stack` describes, never with a loosened pin.
- **An advisory stops the verify and full gates.** It passes only as an exception in
  `config/build/audit_exceptions.toml` with every condition of SEC-13 met, its reason, a review date and a row in
  `docs/security.md`. Never `npm audit fix --force`, never a lower audit level, never an `overrides` entry that breaks
  the tool (decision tree: [guide-review.md](references/guide-review.md) §4).
- **Workflows** pin third-party actions by commit SHA and declare only the `permissions:` they need (SEC-11).

## 8. The security gate and its evidence

`scripts/gates verify`, and `full` before a release, run ruff's `S` rules, pip-audit over `uv.lock`, the npm audit,
gitleaks over the history and `git check-ignore .secrets/` (SEC-13). Then the agent walks the threat model:

1. Each section of `docs/security.md`: do the code locations still exist, do the named tests still pass and still prove
   the claim?
2. Each new input of the milestone (a module, an adapter, a tool, a connection, an upload purpose, a page): a row with
   the countermeasure, the file and function, and the test by file and name.
3. A countermeasure without a code location is a gap: fix it, or list it under "Known limits" with what stays.

The step report names the gate's result and the rows added. How to write a row: [guide-threats.md](references/guide-threats.md) §5.

## 9. Dangerous commands

Before a command that deletes, overwrites, resets or publishes, the agent states **exactly what will be lost**, names
the narrower alternative and **waits for the user's yes**. "Clean up", "start fresh" and "reset" are no yes for the
widest form. These need it in every mode (AUT-02 W1, W4; AUT-08):

| Command | What is lost | Narrower first |
| --- | --- | --- |
| `git push`, a tag, a release (GIT-10) | it is public, mirrors and clones keep it | commit locally; ask |
| `git push --force`, `rebase` or `commit --amend` of pushed commits, `filter-repo` | other clones' history; never by the agent | a new commit that reverts |
| `git reset --hard`, `git checkout .`, `git restore .`, `git clean -fd` | every uncommitted change, untracked files | `git stash`, `git diff` to look first |
| `git branch -D` | a branch with unmerged commits | `git branch -d`, which refuses unmerged work |
| `docker compose down -v`, `docker volume rm`, `docker volume prune -a` | the program's data on its volumes | `docker compose down` keeps the volumes |
| `docker system prune -a --volumes`, `docker image prune -a`, `docker builder prune -a` | images, anonymous volumes, the build cache (a long rebuild) | `docker system df`, then the narrow prune |
| `docker rm -f`, `docker kill` of a container the agent did not start | its unsaved state | `docker stop`, which ends it cleanly |
| `rm -r` in `/data`, an external folder, `records/`, `.secrets/`, a backup | external data, the project's memory | move into a folder the user can check |
| the program's `del …`, `restore`, an import with `--yes` | records, or all data replaced | `--dry-run` first and show what it lists |

Without asking, the agent may remove only what it created itself in this session for testing (a container, a scratch
file, a throwaway branch), one named thing at a time, and says that it did. Real user data is never changed during the
build: tests use fixtures or copies (AUT-08). If the user wants a technical block, the agent's tool can refuse these
patterns with a hook; it is set up only on the user's request.

## 10. Reviewing a change for security

A security review is part of every milestone review (`aquarium-review`) and of any change that touches §1. In short:

1. **Context first:** entries, sign-in, data stores, jobs, services called, trust boundaries.
2. **Passes:** foreign input to sinks; authentication and sessions; who may do what on which record; secrets and
   sensitive data leaving their boundary; configuration that weakens production; dependencies; whether an incident can
   be reconstructed from the log and the audit.
3. **A finding is a trace**, not a pattern: entry, the path through the code, the missing defense, a concrete bad
   result. Then try to disprove it (a check upstream, a constraint, a test); what depends on unseen configuration stays
   "unverified" with the missing piece named.
4. **Report** by severity with file and line; never "secure" or "safe" as a verdict, only what was checked and found.

Passes, the finding form and severities: [guide-review.md](references/guide-review.md).

## 11. Commands

| Command | Does |
| --- | --- |
| `scripts/dev ruff check --select S <path>` | the security rules of ruff (bandit) on a path |
| `scripts/dev python scripts/python_audit.py` | pip-audit over `uv.lock` with the accepted advisories |
| `scripts/dev scripts/vue.py audit` | the npm audit with the accepted advisories |
| `scripts/dev gitleaks git --redact --no-banner` | secrets anywhere in the history |
| `git check-ignore .secrets/` | the agent's secrets folder is ignored |
| `scripts/dev pytest tests/structure/test_environment.py` | `.env`, `.env.example` and Compose hold no secret |
| `scripts/dev pytest tests/unit/entrypoints/web/test_web_protection.py tests/unit/entrypoints/web/test_proxies.py` | host check, throttle, secret key, proxies |
| `scripts/gates verify` | the whole security gate with everything else |

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| SEC-01 | Everything from outside is hostile until checked; the threat model names input, danger, countermeasure |
| SEC-02 | External programs only through one wrapper per tool and the tool runner: list, timeout, absolute path, no secrets |
| SEC-03 | `pathlib`; user paths resolved and checked against the allowed roots; writing only where working data may go |
| SEC-04 | No `eval`, `exec` or `pickle` on foreign data, not even in caches; parameterized SQL; `tempfile` |
| SEC-05 | Secrets from Docker secrets through the reader, never built in; `.env` harmless; secrets in the database through `Sealer` |
| SEC-06 | The agent keeps its secrets only in `.secrets/`, ignored, 0600, and tells the user |
| SEC-07 | Network access, reverse proxy and HTTPS recommended, the user decides; trusted proxies by address |
| SEC-08 | The web protections: debug off, host list, CSP, CSRF, one origin, body limits, headers, secret key |
| SEC-09 | Password hashes, sessions, the sign-in throttle, `reauthenticate`, two-factor sign-in, accesses as hashes |
| SEC-10 | The container: non-root, read-only, no capabilities, `no-new-privileges`, pinned base, local port |
| SEC-11 | Workflows pin actions by commit SHA with minimal `permissions:` |
| SEC-12 | gitleaks and the hooks on every commit; push protection on GitHub where the plan offers it |
| SEC-13 | The security gate with evidence in `docs/security.md`; advisories pass only as justified, dated exceptions |

All in [rules-security.md](references/rules-security.md). Close by: UI-02, UI-03, UI-04, UI-18, UI-19, UI-20, CLI-07
(in `aquarium-backend`); MCP-02, MCP-05 (in `aquarium-external-access`); LOG-11, LOG-14 (in `aquarium-operations`);
DAT-01, BAK-07 (in `aquarium-data`); AUT-02, AUT-08, GIT-10 (in `aquarium-workflow`); STK-04, STK-07 (in
`aquarium-stack`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `@login_required` on each view | the middleware guards everything but `PUBLIC`; the catalog and the use case decide the rest |
| `get_object_or_404(Model, pk=pk)` and go | the lookup within what the requester may reach, or the owner check first (§5) |
| a permission check in the template or the Vue component | the server refuses; the interface only hides |
| `ALLOWED_HOSTS = ["*"]`, `SECURE_PROXY_SSL_HEADER` | `web.allowed_hosts` and `web.trusted_proxies`; Django would believe any machine |
| `@csrf_exempt` for an API, `django-cors-headers` | the Vue app sends the token; one origin, no CORS (SEC-08) |
| `mark_safe`, `|safe`, `v-html`, Markdown to HTML | interpolation only |
| `HttpResponseRedirect(request.GET["next"])` | the program's own addresses only |
| `DEBUG = True` to see an error | the log with the error ID; debug stays off outside development mode |
| `os.environ["API_TOKEN"]`, a token in `.env` or a setting | a Docker secret through `SecretsReader` |
| Fernet or AES in the module for a stored token | `Sealer` for a purpose and the record as owner |
| `random` or `uuid4` for a token, `==` on a secret | `secrets.token_urlsafe`; `hmac.compare_digest` or the program's `code_matches` |
| `subprocess.run(f"tool {name}", shell=True)`, `PATH` lookups | the tool's wrapper and the runner (SEC-02) |
| `requests.get(url, verify=False)` | `Outgoing`, which never switches the check off |
| `pickle` or Django's `LocMemCache` for speed | Halo's JSON caches (SEC-04) |
| locking an account after failed sign-ins | the throttle slows down per address; a lockout lets anyone lock out the owner |
| `npm audit fix --force`, `--audit-level=high` | a justified, dated exception, or a real fix (§7) |
| `uses: actions/checkout@v4` | the commit SHA with the version as a comment (SEC-11) |
| `git push --force` to clean up | a new commit; history is rewritten only by the user |

## 14. Never

- A second way past the tool runner, the file gateway, `outgoing`, `transfer`, the secrets reader or `Sealer`.
- `shell=True`, `eval`, `exec`, `pickle` on anything from outside; SQL from strings; `verify=False`.
- A secret in code, the image, a commit, a setting, `.env` (but `DB_PASSWORD`), a log line, a URL, a result or an error.
- A right checked only in the interface; a record of someone else reached by its ID alone.
- A looser CSP, a CSRF exemption, `*` in a host or proxy list, debug mode in production.
- An advisory silenced without the conditions of SEC-13, a pin loosened, a check weakened to get a gate green.
- A deleting, resetting, force-pushing or publishing command without the user's yes; real user data changed for a test.
- "The program is secure" as a conclusion.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-threats.md](references/guide-threats.md) | a new input, module, tool or connection: tracing input to sinks, Django's defenses and their limits, writing a row of `docs/security.md` |
| [references/guide-secrets.md](references/guide-secrets.md) | a password, token or key: adding a Docker secret, sealing a stored secret, masking, tests, a secret that leaked |
| [references/guide-access.md](references/guide-access.md) | a new or changed command, page or API address: level, grant, owner checks, confirmation, audit |
| [references/guide-review.md](references/guide-review.md) | a security review, a finding, a failing security gate, an advisory of pip-audit or npm audit |
| [references/rules-security.md](references/rules-security.md) | the binding rules of the threat model, tools, paths, secrets, network, web, sign-in, container, workflows and the gate (SEC) |
