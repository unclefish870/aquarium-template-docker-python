# Server side of the interfaces (UI)

The web server and its processes, the Django pages outside the Vue app, notifications, `/llms.txt`, the HTTP API generated from the catalog, uploads and downloads, and calls to other services. The tools and their rules of use are in `aquarium-stack` (STK-02); the CLI has its own file (`rules-cli.md`). Load this file whenever the server side of the web interface or the API is planned, built or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## UI-02 Web server and processes

**Rule.**

- `myprog serve` is the container's main process (PID 1) and supervises its children (CTR-15): one **Granian** (WSGI)
  with Django per web worker, each with one worker on a Unix socket of its own, the **worker process** with the clock
  loop for schedules and the job runner, the Scribe for the documents, and the **Steward**, the one listener on the
  published port, which sends every request to a web worker and again until an answer comes. The processes talk only
  through the databases and the files of the run folder; no Python objects are shared.
- **Web workers from 2 to the logical cores**, each with up to **32 threads**, which grow under load and shrink when
  idle. The program starts with two; the capacity regulator in the Watcher adds one at a time by the load, up to one
  per usable core (the CPU affinity and the cgroup quota, the smaller value), and drains them again (CTR-16). These
  limits are constants in the code, never settings; the one exception is the optional cap `WEB_MAX_WORKERS`, empty by
  default, which only lowers the most, never below two (CTR-16).
- No state that must hold for all users lives in a worker's memory (ARC-01); sessions, sign-in protection, events and
  the queue are in the databases, so any worker can answer any request.
- Live updates use **polling**: endpoints with `after=<id>` and ETag, `304 Not Modified` when nothing changed; the
  Vue app polls through Pinia Colada and pauses in a hidden tab. No Server-Sent Events, no WebSockets.
- Inside the container the Steward binds to `0.0.0.0`, so **authentication is always on**. The Compose templates
  publish the port on `127.0.0.1` unless `network_access` says otherwise; reverse proxy and HTTPS follow SEC-07.
- With the block `external-access`, `serve` also supervises a Granian with `--interface asgi` on its own socket for MCP
  over the network (MCP-05), and MCP's Steward on port 8081; Django stays WSGI.
- `/health` answers without login and reports every child process; the container health check uses the `health`
  command (CTR-10).
- Process supervision, the Steward and the Watcher (CTR-15), the Regulator and the memory emergency mode (CTR-16) and
  the limits of the request body (SEC-08) have their own rules.

**Why.** Granian runs Django with dynamic threads in one small binary; one Granian per worker lets the regulator add,
drain and renew a single worker without touching the others, and the Steward in front keeps every request alive while
that happens. The worker process keeps long work away from the requests. Measuring all the time fits the program to
the machine without a setting to get wrong.
Polling with ETag costs almost nothing when idle and needs no long-lived connections, which would tie up a thread each.

**Rejected alternatives.** "Waitress": one process only, so one slow request or a crash affects everyone. "Gunicorn
or Uvicorn": a second server type for no gain. "One Granian with several workers": Granian cannot change their number
while it runs, and a restart for it closes every connection. "A number of workers measured once at start": wrong for
the same host under another load. "WebSockets or Server-Sent Events": with several processes they need a
shared channel layer (Redis, STK-07), and progress every few seconds does not need them. "A SharedWorker that polls once
for all tabs": hidden tabs pause anyway, so mostly one tab asks; it needs a fallback where browsers lack it (Chrome on
Android until 2026), a second data path next to Pinia Colada and exceptions in the CSP.

---

## UI-03 Outside the Vue app: the islands, the error pages and the maintenance page

**Rule.** Everything runs in the Vue app below `/app/` (UI-05). Outside it Django renders only these pages:

| Page | Kind |
| --- | --- |
| Setup `/setup`: the first account, with the one-time code from the container log, or the restore of a backup (BAK-04) | Vue island |
| Sign-in `/login`, with the two-factor step when `two-factor` is kept | Vue island |
| Signed out `/logged-out` | Vue island |
| Consent `/o/authorize`, only with the block `external-access`: the signed-in user approves a client that asks for access (MCP over the network, MCP-05) and gives it a role | Vue island |
| Errors 400, 403, 404, 405, 500 | Django template with htmx |
| Maintenance 503 | Django template with htmx |

**Islands.** Django renders a frame: Tabler's centered page with the program's name, a mount point that names the
island, and the island's start values as JSON in the page (its texts, the name of the CSRF cookie, where the sign-in
leads), never an inline script. The islands' own bundle (`frontend/src/islands/`) mounts them with the app's
components (password rules and strength as on the account page, the steps, the QR code) and no other code of the app:
no router, store or generated client. Their forms call the sign-in endpoints of the API (`/api/v1/sign-in`,
`/api/v1/setup`, with their schemas, UI-18) with the CSRF token; Django keeps everything that decides: the session,
CSRF, the sign-in throttle, the second factor and the password rules (SEC-09). An island shows each answer in place:
a refusal at its field, the throttle's wait counting down. Without JavaScript the page shows only a `<noscript>`
hint; there is no fallback form. The content security policy is as strict as the app's. No island loads htmx: htmx
and Vue never change the same page.

**Consent.** The consent island shows which client asks, for which user, the host it sends the user back to, large,
and where the client came from (the address of its metadata document an administrator allowed, or that it registered
itself); then the roles the user may give it (UI-18, never `admin`) and the expiry, 90 days preselected. Allowing
creates an access, so the island asks for the signed-in user's password first unless the user confirmed it a few minutes
before (`/api/v1/confirmation`, SEC-09). It then sends a real form with the CSRF token to the authorization endpoint of
`django-oauth-toolkit`, which keeps the code, PKCE and the redirect to the client's registered address; the page's
policy lets the form's answer lead only to that address (`form-action`). "Deny" sends the client `access_denied`. No
client skips the page. Without a session it leads to the sign-in first and back with `next`. It is a sign-in page like
the others: the same frame, the same components, otherwise the same CSP.

**Signed out.** Signing out (`POST /logout`, from the app) ends the session, answers `Clear-Site-Data: "cache"` and
leads to `/logged-out`. Every `401` of the API says why in `X-Aquarium-Signed-Out`: `signed-out` (no session),
`expired`, `password` (changed elsewhere) or `removed` (the account); a session ended by the program keeps its reason
until it expires. The app then goes to `/logged-out?reason=…&next=…`. The page names the reason from this fixed list
(any other value counts as signed out), counts five seconds down visibly and then opens the sign-in, which leads back
to `next`; "Sign in now" opens it at once. Any key, click or focus stops the countdown (WCAG 2.2.1); screen readers
hear the reason and the wait once; nothing on the page moves.

**Error and maintenance pages.** Django templates with **htmx, always**, even where plain HTML would do; htmx is never
removed from them. They are rendered from memory alone: no database, no session, no account, so that they show in full
when the core database fails and during a restore (BAK-04). They look as close to the app as they can: the islands'
frame and the theme the app showed last in this browser. The maintenance page polls `/health` with htmx, whose answer
reloads the page once the restore is over; a 500 names its error ID with a copy button; every error page leads back to
the app. htmx 4 is vendored (version, license and checksum in `targets.toml`); `base.html` lets it ask only the program
itself (`mode: same-origin`), without indicator styles, and swap every answer but 204 and 304. An attribute reaches the
elements inside only with `:inherited`, as the CSRF header on `body` does (`hx-headers:inherited`); the CSP refuses
eval, so no `hx-on` or `js:` value runs. One base template carries the stylesheet, `icons.svg` (Lucide icons through
`{% icon "name" %}`), htmx and the pages' small script from the build (`frontend/src/pages/`), which only copies the
error ID and shows the last theme. Below these pages there is no native fallback: if one cannot render, Granian answers
a bare 500 and the log holds the traceback.

**Why.** The islands look and behave like the app without carrying it: no code of the app loads before the sign-in,
and passwords go only to Django's endpoints. The error and maintenance pages must show when the app, the API or the
database cannot; one fixed server technique keeps them alike in every program.

**Rejected alternatives.** "Sign-in inside the Vue app": the whole app would load before the sign-in and need a
signed-out mode of its own. "The consent page of `django-oauth-toolkit` as it comes": a Django template of another
look, with no texts of the program. "Django pages with htmx for the sign-in": a second look and a second set of
components next to the app's. "A native fallback below the error pages": one more page technique for a case whose
cause the log already names.

---

## UI-04 Django specifics

**Rule.**

| Topic | Django |
| --- | --- |
| Accounts | Django's accounts, each with exactly one role, a group of Django: the fixed roles `read` (the commands of level `read`), `operate` (also those of level `operate`; a new account's role) and `admin` (every command; `is_staff` and `is_superuser` follow it), and custom roles, which grant the commands an administrator chose, of any level, as permissions of Django, one per catalog command, written from the catalog at the start and removed with a pruned command; every role grants what an account does for itself (its own password, preferences and second factor), and only `admin` manages accounts and roles, restores a backup and imports settings, which bring back or change both; the role is checked once for every way in (UI-18); the first account is an administrator, set first as `password_setup` decides (PLN-05); managed through catalog commands (`dir`, `new`, `edit` and `del user`, `edit password`, `dir`, `type`, `new`, `edit`, `ren` and `del role`), in the CLI, the Vue app and the API (SEC-09); with the block `external-access` every user also manages their own accesses from outside, administrators those of all users (UI-18, SEC-09); a custom role the program needs from its first start comes with a data migration of its module; every text people read calls them users (German "Benutzer", the user's own page "My profile"/"Mein Profil"), never accounts, which many programs mean otherwise, such as a customer account; code and API fields keep `account` |
| ORM | every table of the program, with Django migrations per app (DAT-04): accounts, sessions and sign-in protection, the tables of the frame, of the blocks and of the platform in `/config/core.sqlite`, those of the program's own modules in `/config/program.sqlite` (DAT-03); the adapters use it below the ports, raw SQL only where the ORM cannot (DAT-14) |
| Admin | none: every administrative function is a catalog command with the administrator level, shown in the Vue app's administration area; the tables of `django-oauth-toolkit` too are managed only through catalog commands |
| Security | Django middleware and Django's content security policy, configured and tested (SEC-08) |
| Static files | WhiteNoise (UI-10) |
| Entry | `settings.py` only translates the `Settings` object; `myprog manage …` hands only the maintenance commands `migrate`, `showmigrations`, `check` and `clearsessions` to Django and refuses every other one (such as `createsuperuser` or `changepassword`) with exit code 2 and the catalog command to use; no `manage.py` |
| Pages | the islands' frames, the error and the maintenance page of UI-03; `index.html` of the Vue app for every address below `/app/`; the API below `/api/`, the islands' sign-in endpoints included; with the block `external-access` the addresses of `django-oauth-toolkit` below `/o/` (token, consent, revocation, introspection) and the metadata below `/.well-known/` |

**Why.** Django's own mechanisms are mature and well known; using them for what they do best (accounts, sessions,
security middleware) and nothing else keeps the program's logic in its use cases.

**Rejected alternatives.** "Django's admin": it writes past the use cases (no checks, events or undo) and is a second
interface the CLI, API and MCP know nothing about. "Several roles per account, their rights added up": nobody sees at
a glance what an account may do, and an access from outside could not be held to "at most what its account may". "Custom
roles that manage accounts or roles": a role could grant itself everything. "A separate `manage.py`": a second entry point next to the CLI. "`manage` passes everything on": `createsuperuser`
and `changepassword` would manage accounts past the use cases and the audit (LOG-14).
"Custom values in `settings.py`": they would bypass the value precedence (FMT-11).

---

## UI-16 Notifications: Apprise in the base, service provided by the user

**Rule.** The base sends notifications through Apprise (e-mail, ntfy, Gotify, Telegram and many others); whether and
about what the program notifies, the user decides (`notifications`, PLN-05). Which events notify (for example job
finished, job failed, backup failed, a stage of the memory emergency mode) is set in YAML (`notifications.events`).
The service and its access are provided by the user; the Apprise URLs contain credentials and are therefore read from
a Docker secret (SEC-05), and without it nothing is sent. A service that does not answer is tried again with growing
pauses (`stamina`), each service on its own. The agent asks for the service as an open question and helps set it up.
In-app feedback is separate: `notify()` (UI-07); so are the signals and the block `feedback` in the browser (STK-02).

**Why.** Programs that run unattended need a way to report problems. Apprise covers almost every service through one
interface, so the program does not need a client per service.

**Rejected alternatives.** "One fixed channel (e-mail)": users already have their preferred channel. "Notification
URLs in YAML": they contain tokens and passwords.

**Applies when.** Always; the question whenever the program has long-running jobs, schedules or backups.

---

## UI-17 `/llms.txt` for every program

**Rule.** Every program serves `/llms.txt`: a short plain-text description for AI agents with the program's purpose,
the documentation links and the discovery chain (CLI-11), including the OpenAPI document. It is generated from
`pyproject.toml` and the catalog, served without login, and contains nothing the README does not publish.

**Why.** Agents that meet the program through its web address find their way to the commands, the API and the MCP
server without guessing.

**Rejected alternatives.** "Rely on the README": an agent that only knows the URL does not see the repository.

---

## UI-18 HTTP API generated from the catalog

**Rule.** Every catalog command except `serve`, `shell` and `manage` is an HTTP endpoint below `/api/v1/`, named by
its verb and object (`GET /api/v1/dir/file`, `POST /api/v1/set`), behind the login of the web interface, and with
the block `external-access` also open to an access from outside (below):

| Catalog | API |
| --- | --- |
| reading command | `GET`, arguments in the query |
| verb `del` | `DELETE`, arguments in the query |
| every other command that changes data, also one that deletes or overwrites on the way (`backup`, `restore`), and every long-running command, also a reading one (`verify`): it creates a job | `POST`, arguments as one JSON object |
| `reads_without` (`set` without `value`) | additionally `GET` for the reading form |
| `Level` and role | the account's one role decides (UI-04): `read` the commands of level `read`, `operate` also those of level `operate`, `admin` every command, a custom role the commands it grants; an access from outside its own role, within its user's (below); checked for every call in one place, also for a job continued or a schedule's run, else 403 |
| exit code | HTTP status: 2 → 400, 3 → 500 (400 when the call's input is at fault), 4 → 502, 5 → 422, 6, 7 and 130 → 409, 1 → 500; a missing object → 404, not allowed → 403, an old version → 412 |
| confirmation (CLI-07) | `dry_run` returns the preview, `confirm: true` carries it out; without either, 400 |
| `reauthenticate` | a fresh confirmation of the signed-in user's password (`POST /api/v1/confirmation`), else 403 (SEC-09); never through an access from outside |
| secret argument | only in the body of a `POST`, `writeOnly` and `format: password` in OpenAPI, never in a response, masked in the log |

Arguments carry the use case's parameter names (`dry_run`); an argument not given is left out: `null` in the body
answers 400, and in the query an empty value counts as not given, except for a choice. Every error is an `ErrorReport`
as `--json` writes it (CLI-06), with the error ID of the log and the `argument` it is about, so that a form marks its
field; below `/api/` also a missing login (401), a changing call without the CSRF token (403), an unknown address
(404) and an unexpected error (500) answer that way, never with a page or a redirect.

Lists are paged with a cursor (`after`, `limit` with a default of 100 and a maximum of 1000, `next` in the result;
CLI-06). A record that several people may change carries a **version** stored with it, for the smallest unit people
change together (the stored settings: one per subject, so that one account's change never refuses another's); the
result names it, the answer's `ETag` is the version and a mark of the content, a change needs the `ETag` or the
version as `If-Match` (428 without, 412 when the record moved on), and the adapter compares and writes in one step.
Reading answers carry an `ETag` and answer `304` to `If-None-Match`.
Expensive commands have a per-account limit (`calls_per_minute` in the catalog, counted in the container's shared
cache and written to the core database every few seconds, DAT-18; `429` with `Retry-After`). Long-running commands are jobs (DAT-10): the API answers `202` with the job and its address
(`Location: /api/v1/jobs/<id>`), which tells the job's state and, once it ended, the command's result or error; a dry
run answers at once. Endpoints that are no command (the confirmation,
polling for events, the texts, the session the Vue app reads first, the page "About", the web vitals and the errors the
browser reports, the OpenAPI document, and in development mode the workbench's data, UI-12) get an additional schema in
the same generator; a structural test checks that no JSON
endpoint is without a schema.

The program's own generator writes from the catalog: the OpenAPI document (`/api/openapi.json` behind the login, and
`docs/openapi.json` with a drift test), with `x-aquarium` for what the catalog knows beyond OpenAPI (level,
confirmation, version, pages), the TypeScript types, the client, the Zod schemas, the query keys of Pinia Colada,
and per command what the interface must know before calling it (confirmation, password, version, job), which
`confirm()` (UI-07) reads.
`docs/api.md` describes the API in both languages.

**Tested against its document.** Schemathesis generates calls of every operation of `docs/openapi.json`, valid and
invalid, and sends them to the program in-process, signed in as the app is (an integration test, QUA-09): no answer is
a server error, each matches the status codes, headers and schemas the document names, and invalid input, a call
without the sign-in and one with a wrong sign-in are refused. What the document cannot say (a dry run before
`confirm`, `If-Match`, the rules of names and paths) the catalog checks, and the test does not ask that every call the
schema allows succeeds. A finding is fixed in the program or in the document, never by leaving the operation out; only
an operation that needs a service the test has not, such as the external database, is left out, with the reason.

**Access from outside (block `external-access`).** Other programs reach the same API through a second door, run by
`django-oauth-toolkit` (STK-02) and nothing else: it signs them in; the catalog, the roles, the audit and the limits
stay the program's.

- **The door.** `Authorization: Bearer <token>` counts only below `/api/v1/` and for the OpenAPI document, never for
  a page, an island's sign-in endpoint, `/api/v1/confirmation`, an upload, the browser's reports or a command marked
  `reauthenticate`. A call with a bearer token is judged by the token alone: no session, no CSRF token; a call without
  one keeps the session and CSRF as before. Downloads open to an access as to its role (UI-19). MCP over the network
  has a door of its own with the same check (MCP-05); a token issued for one of the two (RFC 8707) works only there.
- **Kinds of access.** A **personal access token** for scripts, `curl` or a home automation, which a user creates for
  themselves; an **OAuth client** with client credentials for another service (for example n8n), its client ID and
  secret; and an **MCP connection**: an MCP client over the network signs its user in by the authorization code with
  PKCE, and allowing it on the consent island (UI-03, MCP-05) creates the connection of that user and client, with the
  role and expiry chosen there; allowing it again replaces it. Every kind is listed and revoked the same way; revoking
  a connection ends its tokens and refresh tokens at once, and `new access` makes none. A token or a secret is shown
  once, at creation, and stored only as its hash (SEC-09).
- **Role.** Every access has exactly one role, chosen at creation: `read`, `operate` or a custom role, **never
  `admin`**. It is the access's OAuth scope. At every call the access may run what its role grants and its user's
  role grants at that moment, never more; a user whose role shrinks takes their accesses with them. A custom role with
  commands of the level `admin` may be given; on creating and assigning, the program says plainly what stays closed
  from outside all the same. Never through an access, whatever its role: a command marked `reauthenticate`, and
  managing users, roles and accesses.
- **Expiry.** The user chooses it at creation, 90 days preselected; "never" is allowed and shown in every list of
  accesses.
- **Refusals.** A missing, wrong, expired or revoked token answers `401` with `WWW-Authenticate: Bearer` and an
  `ErrorReport`; a command outside the access's role `403`. Wrong tokens count in the sign-in throttle (SEC-09);
  `calls_per_minute` holds per user and in addition per access.
- **OpenAPI.** The document names the security schemes, OAuth 2 with client credentials and bearer, and the security
  of each operation; the authorization code of MCP stands as a scheme of its own (`mcp`) that no operation names, since
  its tokens count for `/mcp` only, and the API reference leaves it out of "Authorize"; `x-aquarium` of every operation says whether an access from outside
  may call it, and a test holds the door to it; Schemathesis calls every open operation with an access's token too.
  With the block the program promises no breaking change inside `v1`: the fast gate compares `docs/openapi.json` with
  the one of the last stable version (the newest tag `vX.Y.Z` from `v1.0.0` on; 0.x promises nothing yet) with oasdiff, a change it rates breaking fails, and a breaking
  change waits for `/api/v2/`. A set of values in an answer that a later version may add to is marked from its first
  release on, `Annotated[Literal[...], GROWS]` or `Annotated[SomeEnum, GROWS]` (`app.kernel.json_value`): the schema
  states it with `x-extensible-enum` as well, so a new value is no breaking change; marked later, it no longer helps,
  because oasdiff reads the mark in the released version.
- **HTTPS.** An access from outside presumes HTTPS; without it the program warns plainly (SEC-07).

**API reference (block `external-access`).** The administration area of the Vue app has a page "API" that embeds
Swagger UI in one wrapper component, reading `/api/openapi.json`; there is no other Swagger route. In operation it is
read-only ("Try it out" off), in development mode "Try it out" is on. This is the only place where three exceptions
apply, and only here: Swagger UI brings React and manages its own DOM (STK-04); its own labels stay English, with a
short note in the UI languages from i18n at the top ("the API is code, its reference is in English"); its look is
brought as close to Bootstrap as possible by a custom stylesheet that maps Swagger UI's classes to the tokens of
`ui.json`, in light and dark. Everything else applies in full: administrators only, CSP without loosening, a workbench
section, keyboard operation, and the contrast measurement, whose findings are fixed in that stylesheet.

**Why.** One catalog entry gives the CLI, the API, MCP, the documentation and the browser's types and checks. Nothing
is described twice, so nothing can drift. A second door to the same API lets scripts and agents do what a user may,
with no second description; each access is one thing with one role that its user can revoke, and a maintained tool
keeps the OAuth details right.

**Rejected alternatives.** "Django REST Framework or Django Ninja": a second description of every command next to the
catalog (STK-07). "API keys of our own or `djangorestframework-api-key`": a custom store of secrets with its hashing,
expiry and revocation, or a package that needs DRF; and MCP over the network needs OAuth anyway. "JSON Web Tokens":
they cannot be revoked before they expire. "A bearer token on every address": a stolen token would open the pages and
the password confirmation. "`admin` for an access": one leaked token would be the whole program. "CORS for scripts in
other origins' browsers": the one origin stays closed (STK-07); a service calls from its server. "`DELETE` for every
command that deletes data": `DELETE /api/v1/backup` would surprise every client and proxy, which read `DELETE` as
"remove this address". "A checksum of the record as its version": there is a moment between comparing and writing.
"openapi-typescript or another generator for the browser types": a heavy tree of dependencies for what the catalog
generator already knows. "Hand-written endpoints": they drift from the CLI. "Swagger UI on a route of its own": a
second interface outside the Vue app.

**Applies when.** Always; the access from outside and the API reference with the block `external-access`.

---

## UI-19 Uploads and downloads only through `transfer`

**Rule.** Every file the browser sends or receives goes through the module `transfer`, also a small one: uploads in
pieces after the tus protocol (they continue after a broken line and a reload), downloads as streams that continue
with `Range`. Nothing else in the program takes a file from a request (`request.FILES`) or answers with one
(`FileResponse`, `StreamingHttpResponse`); structural tests refuse it outside `entrypoints/web/transfer.py`, and
`tus-js-client` outside `frontend/src/transfer/upload.ts`.

A module that takes or gives files registers a **purpose** in `parts.uploads` or `parts.downloads` of
`src/app/wiring.py` and leaves `transfer` as it is:

| Purpose | Fields |
| --- | --- |
| `UploadPurpose` | `name` (in the API), `access` (`Access.ADMIN` or `Access.ACCOUNT`), `take` (gets the complete, checked file and answers what the browser learns), `max_bytes` (below `transfer.max_upload_gb`), `suffixes`, `setup` (also before the first account) |
| `DownloadPurpose` | `name`, `access`, `open` (finds the file by its key for the caller, as a stream with its size; its `sent` runs once the last byte went out, for a file fetched only once), `command` (for `Access.ADMIN`: the catalog command whose right opens it to another role too, `dir_backup` for the backups) |

`take` is the use case's port: it writes the file through the file gateway (ARC-14) and answers its SHA-256 from that
write, never by reading the file again; the purpose `files` of the example module is the reference (ARC-08), the
backups the first purpose of the template. Pieces lie in `/config/inbox/` until the upload is complete; the free space
is checked before an upload starts and for every piece, an upload that got no piece for `transfer.unfinished_hours` is
removed (DAT-17), and only the account that started an upload continues or sees it. With the last piece, `take` gets
the complete file under a second name (`<id>.taken`, a hard link), while the pieces' file stays until the upload is
finished: when the worker ends in the middle of `take`, the last piece comes again, and an upload that is complete but
has no result yet is taken again, so that no complete upload is lost. On its pages the program uses the
components of `frontend/src/transfer/`: `UploadZone` (drop zone and file choice, progress, pause, cancel, continue) and
`DownloadButton`, and `ExportButton` for the CSV export of a list (DAT-06, purpose `export`); the workbench shows them
(UI-12). The CLI takes a file by its path in `/data` or an external path, or from the standard input, and gives an
export on the standard output, never through `transfer`.

**Why.** Large files over a NAS's network break off; a form upload starts again from the first byte and holds the whole
body in a request. One module with one protocol gets the pieces, the limits, the rights and the free space right once,
and every purpose a program adds inherits it.

**Rejected alternatives.** "A form field and `request.FILES` for small files": two ways for the same thing, and the
small file becomes large later. "A tus or Range package for Django": none is maintained well enough; the parts of
the protocols the program needs are small. "Downloads as links to a static folder": no rights per purpose, and the
file would have to be copied there first.

**Applies when.** Every upload and download of the program.

---

## UI-20 Calls to other services: one way, set up in the app

**Rule.** Every program can call other services, sending them commands and reading their state over their APIs: the
calls out are part of the core (BLK-01). Every call goes the one way of `app.platform.outgoing`, the only module that
imports `httpx2`, or through its library bridges `app.platform.outgoing_requests` (`RequestsAdapter`) and
`app.platform.outgoing_httpx` (`HttpxTransport`, `AsyncHttpxTransport`, imported only by module adapters whose library
ships classic `httpx` and by the WebDAV adapter of the file gateway; see STK-06); an adapter of a business module builds
the request of the other API (a path below the connection's base address, its parameters and body) and reads the answer,
and the one way does the rest (ARC-08):

- **Need and values.** What the program calls is fixed when it is built: each service is a need in
  `connections.needs` of `app_config.yaml`, with its purpose, the ways it may sign in (`none`, `bearer`, `header`,
  `basic`), the path that tells whether it answers, an optional `multiple: true` when an installation connects to
  several endpoints of the same kind (for example several weather stations or printers), and a text
  `status.connection_name.<need>` in every UI language. Where a service is and its secret belong to the installation:
  an administrator sets a single need on the "Connections" page or with `edit connection` and
  `edit connection-secret`, and adds named instances of a `multiple` need with `new connection <name> --need <need>`
  (globally unique `<name>`, never ending in `_ca`, the end of a connection's CA secret `connection_<name>_ca`); a
  named connection whose need an update no longer has as `multiple` is never called, `dir connection` lists it, and
  `del connection` removes it; the Docker secret `connection_<name>` wins over a secret set in the app, which is kept
  encrypted through `Sealer` (`app.platform.sealed`, purpose `"connections"`, SEC-05). The composition root hands the
  adapter a function that gives the caller of its need at each use, `caller_of(connections.reach(name, need=...))`
  (`app.modules.connections.adapters.http_outside`), and `Connections.for_need` lists the instances of a `multiple`
  need, so a module chooses only among its own; a connection without its values is "not set up", and the adapter's
  command says so.
- **File servers.** A need has a `kind`: `http` (the default, a service with an API), or `webdav` or `sftp` for a file
  server that the file gateway reaches as a remote area, named by an entry of `external_paths` with `connection` and
  `folder` (DAT-01); a file server's need is never `multiple`. WebDAV signs in like a service and goes the one way
  through `routed_client` of `outgoing_httpx`, its probe a `PROPFIND` of depth 0. SFTP has an address
  `sftp://user@host[:port]/folder` (from the server's root; without a path the user's home), tells a server's free space
  only where the server does, and signs in with `password` or `key`, a private key only as the Docker secret
  `connection_<name>`, never in the app; it trusts only the host key an administrator pins (`edit connection
  --host-key`, one line as `ssh-keyscan` shows it), without which the connection is not ready, and a host key stays
  only with the same server. SFTP cannot go the one way: its adapter in the file gateway (`sftp.py`, asyncssh and
  sshfs, STK-06 item 3) keeps the same boundaries: it resolves the host and refuses the same addresses before it
  connects to the checked address, uses no agent, no `~/.ssh` and no proxy, keeps the connection's limits and refuses
  transfers above 10 MiB in web and MCP workers (DAT-10).
- **Only the connection's host.** A request goes to the scheme, host and port of the base address, its path below the
  base path; an absolute URL, `//`, `..` or a query in the path is refused. Redirects are followed only for `GET` and
  `HEAD`, at most three, to the same origin and never from HTTPS to HTTP. Loopback (the container itself), link-local
  (a cloud's metadata), multicast, unspecified and reserved addresses are refused after the name is resolved; private
  networks are allowed, since home services live there.
- **Limits always, buffered up to 10 MiB and streamed above.** Connecting 5 seconds, reading 30 (per connection up to
  600). `call` reads buffered answers up to `MAX_BYTES` (10 MiB by default). `stream` (context manager returning
  `StreamedAnswer` with `status`, `headers` and `chunks()`) and `relay` (for the library bridges) buffer transfers up to
  `BUFFER_BYTES` (10 MiB) in memory with the whole-answer deadline as before; transfers above 10 MiB in either direction
  stream piece by piece without growing in memory (for chunked answers that cross 10 MiB, the buffered prefix is
  delivered first), protected by the idle read timeout (`outgoing_unreachable`) and a minimum average rate of 64 KiB/s
  over 60 seconds (`STREAM_MIN_RATE`, `outgoing_too_slow`, overridable per call or adapter). Streaming transfers have no
  default size ceiling so large files work (an adapter may set `max_bytes`, raising `outgoing_too_large`), and packed
  responses remain refused (`Accept-Encoding: identity`, `outgoing_packed`). Streaming above 10 MiB is allowed only in
  jobs and the CLI: web and MCP workers refuse it with `outgoing_stream_in_request` (DAT-10). A large download in a job
  passes `answer.chunks()` straight to the file gateway (`FileArea.write`), which writes atomically via a `.part` file,
  checks the disk reserve and renames on completion. The certificate is always checked, against the system's
  certificates or the service's own authority (`connection_<name>_ca`), never switched off; no proxy or `.netrc` from
  the environment. `RequestsAdapter` refuses `verify=False`, `cert` and `proxies` with `outgoing_option_refused` and
  ignores a library's CA path.
- **Tries again only what does no harm twice.** `GET`, `HEAD`, `OPTIONS`, `PUT`, `DELETE`, and a `POST` or `PATCH`
  with an `Idempotency-Key`, after a failed connection, a timeout or 429, 502, 503, 504, through stamina, waiting for
  `Retry-After` up to a minute; a command to another program is never sent twice by accident. Streaming transfers retry
  only before the first byte is delivered, and streaming uploads only when rewindable (such as a seekable file); in
  `relay`, after retries are exhausted a remaining 429/502/503/504 is returned to the calling library, redirects are
  left to the library so each hop is checked again, and the library may set its own auth headers only when the
  connection uses `auth: none` (otherwise `outgoing_header_not_allowed`).
- **The secret never shows.** It is masked in the log (LOG-11), sent only in its header, and no answer, export, audit
  entry or MCP result holds it; the log names connection, method, path without query, status, time, tries and (for
  streamed transfers, at the end) bytes (`outgoing_call`, `outgoing_failed`).
- **Plain HTTP with a warning.** An `http://` address works, since many services in a home network have no TLS; the
  page, `dir connection` and the status say that calls and their secret travel readable.
- **Long calls and large transfers are jobs.** A command whose calls can take longer than a request or transfer more
  than 10 MiB is `queued` (DAT-10).
- **Reachable or not.** Every single need and every named instance of a `multiple` need is a connection of the status
  page, `status` and `/metrics` (UI-13), asked at most every half minute (a `multiple` need with no instances shows as
  none set up); `type connection` asks now. The probes run eight at a time and a status waits five seconds for them:
  one not done by then shows its last state, or that it is being checked (no `connection_up` in that scrape), so many
  instances that do not answer never keep the status past its time. A named instance shows as `<name> (<need>)`;
  who is no administrator sees neither where a connection goes nor the names an administrator chose, only
  `<need>_1`, `<need>_2`, … The program's health never depends on another service.
- **Webhooks** send chosen events to other services: an administrator names an address and its events, from
  `connections.webhook_events` only; every delivery is signed after Standard Webhooks (`webhook-id`,
  `webhook-timestamp`, `webhook-signature`), its secret shown once. Every process stores the
  events with those of the event table (`webhook_event`, LOG-09), the worker posts them every five seconds and tries a
  failed one again after 5 seconds, 5 and 30 minutes, 2, 5 and 10 hours, then logs `webhook_failed`; ended deliveries stay `connections.deliveries_keep_days` (DAT-17).
- **Only administrators, never from outside.** The commands of connections and webhooks are for administrators and
  are never reachable through an access from outside or MCP (UI-18): whoever sets an address decides where the
  program's calls go. A webhook opens no door; a service that controls the program uses the external API.
- **Tests never reach the network:** `httpx2.MockTransport` and a resolver of their own (plus a local loopback server
  with a test resolver for streaming RSS checks); structural tests keep `httpx2`, `requests` and `httpx` in their
  three bridge files (`outgoing.py`, `outgoing_requests.py`, `outgoing_httpx.py`), `outgoing_httpx` in module adapters
  and the WebDAV adapter only, `asyncssh`, `sshfs` and `webdav4` in their adapters of the file gateway, and
  `verify=False` out of the code.

**Why.** Calling another service is the most common way a self-hosted program becomes a bridge into the home network:
an address that leads to the router, a redirect to a cloud's metadata, a token in a log line, a command sent twice by
a retry. One way that knows all of this protects every adapter a program adds; values in the app fit the user of a
NAS, whose services have their own addresses.

**Rejected alternatives.** "Every adapter with its own client": each would forget another protection. "Connections
only in the configuration": every address of a home network differs, and a change would need a terminal. "Any address
an administrator types, without a need": code that calls nothing is no use, and the attack surface grows. "Incoming
webhooks here": they are a door from outside and belong to `external-access`. "Refuse plain HTTP": home services
without TLS could not be used at all.

**Applies when.** The program calls a service outside it, or sends webhooks.
