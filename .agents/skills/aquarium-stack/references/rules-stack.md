# The package (STK)

Aquarium delivers one package: for every purpose exactly one tool, shipped, tested and given a fixed rule of use. This
file holds the package, its purpose table, how tools are used, extended and blocked. Load this file in every phase,
and always before choosing, adding or replacing a tool, library, framework or package.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## STK-01 One way: the package gives one tool per purpose

**Rule.** For every purpose in the purpose table (STK-02) the template ships exactly one tool. A program uses only what
it needs, but whatever it needs for a purpose in the table comes from the package, used by its rule of use. There is
never a second tool for the same purpose, and never a second way inside a tool (for example API calls only through the
generated client, styles only through the stylesheet and the tokens, background work only as a job). What the package
does not cover is added freely by the rules of STK-06.

The same holds for the program's own mechanisms: a new need is built on what the program already has, never as a
second way beside it. A copy of the backups to another place takes the built-in backup and copies its archive through
the file gateway (ARC-14); a recurring task is a schedule of a job (DAT-16); a message goes through `notify` (UI-16), a
call to another service through `outgoing` (UI-20); events, audit, status, metrics and settings are extended, never
repeated. The agent first looks for the mechanism that covers the need or can be extended, and extends it; where none
can, it names the reason as STK-06 asks and asks the user.

**Why.** Programs built by different sessions and different agents stay alike: every agent finds the same tools in the
same places, every review knows what to expect, and the template tests every tool once for all projects. Two tools for
one purpose mean two patterns, two sets of failure modes and twice the maintenance.

**Rejected alternatives.** "The agent picks the best tool per project": projects drift apart and end up with three
HTTP clients. "A fixed tool list without rules of use": overlapping tools would still be used side by side for the same
case. "A small way of its own for one need", such as copying `/config` with rsync or a timer thread for a recurring
task: it gives up what the mechanism it repeats guarantees (a consistent backup, the queue, the audit) and has to be
kept working on its own.

---

## STK-02 The purpose table

**Rule.** Every tool of the package has one row: purpose, tool, rule of use (when it is used), not for (when it is
explicitly not used), and kind: **base** (always present, never asked for, never pruned) or a **building block**
(shipped and tested, removed when the program does not use it; STK-03). A building block is either asked for in every
planning or kept by need of the interface concept; BLK-02 names the kind of each. Every tool has tests, and every tool
of the interface with a visible part a section in the workbench (UI-12).

**Operation and backend**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Program type | web interface, CLI and HTTP API (UI-01) | always; there are no CLI-only programs | base |
| Base image and runtime | `debian:13-slim` by digest, Python from python-build-standalone (CTR-02, CTR-03) | missing system parts as Debian packages from a fixed snapshot (CTR-05) | base |
| Packages | uv for Python (`uv.lock`), npm for the frontend (`package-lock.json`), each with checksums and 5 days of waiting time (CTR-05, REL-02) | add, update and remove only with them, in the dev container; never pip | base |
| Processes | one container; `serve` is PID 1 and supervises the web server and the worker process (UI-02) | the processes talk only through the database | base |
| HTTP server | Granian (WSGI) (UI-02) | one Granian per web worker, from 2 up to one per usable core by the load, up to 32 threads each (CTR-16) | base |
| Web framework | Django (UI-04) | its ORM only for accounts, sessions and sign-in protection | base |
| Static files | WhiteNoise, with Brotli and gzip copies written at build (`scripts/vue.py build`, the image's `build` stage) | hashed names `immutable`, `index.html` `no-store` (UI-10); never compressed per request | base |
| Commands | the command catalog (CLI-02) | single source for CLI, API, MCP, schedules and the command palette | base |
| HTTP API | generated from the catalog, `/api/v1/`, OpenAPI (UI-18) | long-running commands are jobs; signed in by the session of the Vue app, from outside only with `external-access` | base |
| Sign-in from outside | `django-oauth-toolkit` with `jwcrypto` (UI-18): personal access tokens, OAuth clients with client credentials, the MCP authorization with PKCE, its tables in `core.sqlite` | only to sign in other programs; the API, the catalog, the roles, the audit and the limits stay the program's; no Django admin, no DRF | building block `external-access` |
| Generated code | the program's own generator from the catalog: OpenAPI, TypeScript types, client, Zod schemas, query keys (UI-18) | not for hand-written endpoints without schema | base |
| Live updates | polling with `after` and ETag/304 through Pinia Colada (UI-02, UI-08) | no Server-Sent Events, no WebSockets | base |
| AI agents | MCP from the catalog with the official SDK (MCP-01), stdio locally, Streamable HTTP in a second Granian process over the network (MCP-05) | never password, two-factor or access commands; never Uvicorn | building block `external-access` |
| Background work | the program's own job system, queue in SQLite, every job a child process (DAT-10); Django Tasks (`@task`) on the same queue for code that speaks Django's task API | fair slots by the container's offer, retries, time limit; no setting for how many | base |
| Items of a job at a time | `adaptive-concurrency`'s `Controller` behind `platform/parallel.py` (DAT-11) | only the decision; pool, order and progress stay the program's | base |
| Schedules | the program's own clock loop in the worker process, `croniter` only in `platform/cron.py` | cron string plus short forms | base |
| Job load | `psutil` in the adapter of the job processes, imported only by the worker that measures | share of a core and memory per job | base |
| Internal data | SQLite (`core.sqlite` for the frame, `program.sqlite` for the modules' own data, DAT-03) through Django's ORM and sqlite-multiwriter, migrations per app (DAT-04, DAT-11, DAT-14) | the program's own information first in the database; every process writes at once, every write transaction runs again after a conflict; never plain SQLite as a fallback | base |
| Other files on `/config` | `ConfigFiles` (`platform/config_files.py`), the one writer of `/config` (DAT-05, ARC-14) | atomic, relative paths, never through a symbolic link, free space checked | base |
| Working files | the file gateway (`platform/gateways/file_gateway/`): fsspec for reading, listing, moving and removing, boltons' `AtomicSaver` for writing, pathvalidate for names (ARC-14); for a remote area webdav4 on the httpx bridge (WebDAV) and sshfs with asyncssh (SFTP) (DAT-01, UI-20) | `/data` and the external paths only through `FileArea`; the packages nowhere else | base |
| External database | SQLAlchemy 2 (ORM for the program's own database, Core with reflection for a foreign one), Alembic, `psycopg` 3 on Debian's `libpq5`, `PyMySQL` (DAT-13) | PostgreSQL, MariaDB, MySQL, a SQLite file; only in `platform/gateways/relational_gateway/` and `adapters/sql_*.py`; silent without `DB_HOST` or a file | building block `external-db` |
| Retries on the way out | `stamina` (file gateway, relational database gateway, notifications, tool runner) | growing waits with a limit, then an error after ARC-09 | base |
| External programs | the tool runner `platform/tools.py`, one wrapper per tool behind a port, the tool directory (SEC-02) | never `subprocess` anywhere else; a job starts only while its tools are there and fit | base |
| Notifications to the outside | Apprise in `platform/notify.py` (UI-16) | chosen log events; the service is the user's, its URLs a Docker secret; never a client per service | base |
| Calls to other services | `httpx2` in `app.platform.outgoing` (`call`, `stream`, `relay`, `httpx2_transport`, `httpx2_async_transport`), plus library bridges `app.platform.outgoing_requests` (`RequestsAdapter`) and `app.platform.outgoing_httpx` (`HttpxTransport`, `AsyncHttpxTransport`) (UI-20, STK-06): one way with the connection's host, time limits, buffered up to 10 MiB and streamed above in jobs/CLI, retries that do no harm twice, the secret masked; webhooks signed after Standard Webhooks | never a second HTTP client outside those three bridge files; tests with `MockTransport` | base |
| Protection of changed data | the module `protection`: copies of the originals, the undo log, `undo job` (DAT-12) | the safeguard per operation is the user's choice | base |
| Backup signature | Ed25519 from `cryptography` (BAK-03) | the key never in a backup | base |
| Encrypted backups | AES-256-GCM from `cryptography` in `app.platform.encryption`, the key derived with scrypt from the password of the Docker secret `backup_password` (BAK-07) | only when the plan asks for encrypted backups; never a second cipher | building block `backup-encryption` |
| Secrets in the database | `Sealer` in `app.platform.sealed` (AES-256-GCM from `cryptography`, key per purpose from the program's secret key, owner-bound, SEC-05) | every secret a module keeps in the database; never a second AES-GCM or Fernet wrapper | base |
| Access data of users | `SecretVault` of the module `vault`, the page "My access data" (SEC-05) | what one user signs in with at another service; what every user shares is a connection (UI-20) | building block `user-secrets` |
| Caches | Aquarium Halo through Django's cache framework: Halo 1, the blade cache, with cachetools in each process; Halo 2, the rack cache, with diskcache on a tmpfs for the container; the kept results among the documents (DAT-18) | one cache per kind of data, copies only, never pickled; kept current by versions; sized by the memory regulator | base |
| Document-like program information | TinyDB with tinydb-smartcache, sortedcontainers for indexes and Python's `json` (`files.encode_json`); every change a changeset of whole documents (`app.platform.document_record`), written by the Scribe (DAT-07) | read in every process, written by one; every change sets or deletes a whole document | base |
| Reference data | reference database from CSV seeds (DAT-09) | – | base |
| Configuration | files in JSON, YAML and XML, TOML for the build (FMT) | values may be loaded into the database at start | base |
| Passwords | Django (scrypt), catalog commands with secret arguments (SEC-09) | never through MCP, only in a `POST` body | base |
| Two-factor sign-in | TOTP of its own, QR code with `segno` (SEC-09) | the user decides in planning | building block `two-factor` |
| Backup | `backup`, schedule as a preset entry (BAK) | internal data; working data only on request | base |
| Measuring | `/metrics`, `dir metric`, the Core Web Vitals of the app with `web-vitals`, load test in the verify and full gates | the browser reports fixed names only (LOG-13) | base |
| Tests | pytest with `pytest-xdist`, `pytest-randomly`, `pytest-timeout` and `pytest-socket`, Hypothesis, Schemathesis against the API's document (UI-18), Vitest with MSW, `@vitest/coverage-v8` and `fast-check`, Playwright with `axe-core` and a visual comparison with Pillow, mutmut and Stryker (QUA-09) | – | base |
| Code checks | ruff, mypy, import-linter, deptry, vulture, typos; Biome, ESLint, stylelint, `vue-tsc`, type-coverage, knip, dependency-cruiser (QUA-14, QUA-16) | every finding is fixed; an exception names its reason | base |
| API stability | oasdiff, `docs/openapi.json` against the last stable version in the fast gate (UI-18) | no breaking change inside `v1`; a breaking change waits for `/api/v2/` | building block `external-access` |

**Interface**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Islands | Vue islands of their own bundle on Tabler's centered page, framed by Django (UI-03) | only setup, sign-in (with the two-factor step) and signed out; the app's components, no other code of the app, never htmx | base |
| Server pages | Django templates on Tabler's centered page and **htmx, always** (UI-03) | only the error pages 400, 403, 404, 405, 500 and the maintenance page 503, from memory without database or session | base |
| Program interface | Vue 3, TypeScript, Vue Router with typed routes, Pinia (UI-05) | Pinia only for interface state | base |
| Build | Vite (UI-10) | hashed names and manifest; `dev` with hot reload in development | base |
| Styling | Tabler's Sass with the Bootstrap 5.3 it ships, tokens from `ui.json` at build (UI-06, UI-11) | only the parts in `frontend/src/styles/_tabler.scss`; never Tabler's or Bootstrap's JavaScript, Tabler's icons, extra stylesheets or theme settings; utilities only for spacing, alignment and grid | base |
| Modern finish | the modern layer `frontend/src/styles/_modern.scss` on tokens (UI-11): glass, lifting and pressing, gradient frame, shimmer, dot grid, stacked toasts | an effect it lacks comes in by STK-06: built on tokens in a partial of the program's own, else the smallest maintained tool | base |
| Layout | Tabler's vertical sidebar, header, page header and body and footer as the app's frame (`frontend/src/app/frame/`); every view starts with `PageHeader` | no other of Tabler's layouts | base |
| Fonts | Geist and Geist Mono through `@fontsource-variable`, Latin only, built into the stylesheet | the template's default: the agent asks in the design phase (PLN-16), and another font replaces it self-hosted, with a free license, only the needed character sets, named in the tokens and shown in the workbench; never a font service | base |
| Components | BootstrapVueNext (UI-07); the template's own components on Tabler's parts, in the table below | custom components only where neither has one | base |
| Upload and download | the module `transfer` on the server: uploads in pieces after the tus protocol, downloads as streams with `Range`, each for a purpose a module registers (DAT-01); `tus-js-client` only in `frontend/src/transfer/upload.ts`, with `UploadZone`, `DownloadButton` and `ExportButton` (every list as CSV, DAT-06) | every file the browser sends or receives, also a small one; never `request.FILES`, `FileResponse` or `StreamingHttpResponse` outside `entrypoints/web/transfer.py` (structural tests) | base |
| Server state | Pinia Colada over the generated client (UI-08) | no hand-written `fetch`, no axios | base |
| Forms | the program's own `useForm` with Zod 4, schemas generated from the catalog (UI-08) | the server stays authoritative | base |
| Data tables | TanStack Table | every interactive table; plain display stays `<table>` | base |
| Long lists | TanStack Virtual | from about 200 rows, and log views | base |
| Search in the browser | Fuse.js | only small lists already loaded (command palette, `ComboBox`, navigation, settings); data search on the server | base |
| Behavior | VueUse 14 `core`; `integrations` only for `useSortable` and what BootstrapVueNext needs (UI-09) | `useFetch`, `useAxios`, `useEventSource` never; `useStorage` only for device comfort | base |
| Code and longer text | CodeMirror 6 in the program's own `CodeEditor` (JSON, YAML, Markdown, Python, SQL, TOML, Shell, each loaded on use), `DiffView` with `@codemirror/merge`, `WordDiff` with jsdiff | only for reading where a value is code (arguments, answers, configuration) or for a value that is code; Tab leaves the editor; no other editor or diff package | base |
| Password strength | zxcvbn-ts with the common and German dictionaries, loaded on use (`PasswordStrength`) | a hint while one types; the server's password rules decide | base |
| Motion | AutoAnimate for lists; CSS for a single element (Vue `<Transition>` to fade in and out, a change of color or opacity, lifting and pressing on `ease-spring`); motion-v (`frontend/src/components/motion.ts`) only for motion on the spring: an element that comes and goes moving (`AnimatePresence` with `exit`), or is pulled and springs back; Number-Flow for a changing figure (`StatCard`, the numbers of a sentence with `RollingText`, the counts of the event filter); the browser's View Transitions API for the change of view (`frontend/src/app/transitions.ts`: the router cross-fades two views, `transition()` two states of one view) | off with `prefers-reduced-motion` (`MotionConfig` around the app; no view transition then, nor without the API); never motion-v's `mode="popLayout"` or `AnimateView`, which write a `<style>` element | base |
| Icons | `@lucide/vue`; `icons.svg` and `{% icon %}` on the error and maintenance pages | the only icon set | base |
| Texts | i18n JSON, `GET /api/v1/texts`, the program's own `t()` with `Intl` (UI-15) | no second translation system | base |
| Feedback and confirmation | `notify()` on BootstrapVueNext toasts, `confirm()` with the dry-run preview (UI-07) | no toast or dialog library | base |
| Keyboard navigation | command palette (Ctrl+K) from the views of the router, the catalog's commands they offer and the frame's actions, filtered by permission; shortcuts registered in one place, help with `?` | a command with arguments opens its view, the palette never runs it | base |
| Theme | light, dark or system per account, stored on the server (`set ui.theme … --user`), `data-bs-theme` on `<html>` | without a choice the device's setting | base |
| Connection and new versions | the notice "no connection, reconnecting" while `/health` does not answer, and "new version, reload" when the session reports another version | never an automatic reload | base |
| Tabs in step | a `BroadcastChannel` between the app's tabs of one browser (UI-05) | signing out and a changed preference reach the other tabs at once; a browser without it keeps the poll | base |
| Signals outside the page | native Badging, Wake Lock and Web Locks, one composable (`useSignals`) run by the frame | for the account's own jobs, always on: the number of those that wait or run in the tab's title and on the app icon, a red dot on the tab's icon (`/icon-alert.svg`) after a failure until the list of jobs is seen, the screen awake during a restore or an upload; one tab signals | base |
| Loading state | skeletons: `SkeletonLines` on Bootstrap's placeholders | no spinners for page content | base |
| Avatars | initials on a color of the palette of `ui.json`: `InitialsAvatar`, `AvatarStack` | no pictures | base |
| Installable app | web app manifest with icons and shortcuts; service worker from vite-plugin-pwa (Workbox) | only the app's shell: the build's files, and the page from the server first (its CSP nonce), the last one kept for offline; never API, sign-in or error pages; a new version on the user's reload; no Web Push; no second service worker | building block `installable-app` |
| Date, time, color, range input | native `<input>` elements | no picker library | base |
| Contrast | measured in the browser over the workbench, WCAG's ratio and APCA's Lc with Color.js; start check of `ui.json` (UI-14) | WCAG is the gate, APCA advises | base |
| Workbench | the style guide `/app/styleguide`, only in a development build, with its data from `GET /api/v1/workbench` (UI-12) | never in the image's bundle | base |
| Demo data | Faker with a fixed seed and reference date, development only (UI-12) | only for the workbench's examples and tests; never in program code or the image | base |
| Charts | Apache ECharts with vue-echarts | every chart | base |
| Putting a list in order | `SortableList` on `useSortable` with SortableJS: dragged by a handle, the same with Space and the arrow keys, every step announced (UI-14) | an order the user decides that matters; not for sorting by a column, which is the table's | building block `sortable` |
| Arrangeable dashboard | `DashboardGrid`: GridStack inside one wrapper component that owns the tile frames, moved by a handle and resized at a corner, the same with Space, the arrow keys and Shift, every step announced (UI-14) | layout per account on the server, a document of the module `dashboard` (`useDashboardLayout`, `edit layout`); one column on a narrow screen | building block `dashboard` |
| Resizable panes | `PaneSplit`: splitpanes in one wrapper, each splitter named after its panes and moved with the arrow keys (UI-14) | list and detail, log and controls; the sizes a comfort of the device in the browser; stacked on a narrow screen | building block `panes` |
| Log and output view | ansi_up inside TanStack Virtual | display only, never an interactive shell | base |
| API reference | Swagger UI inside one wrapper component on the administration page "API" (UI-18) | administrators only; read-only in operation, "Try it out" in development mode; the only place Swagger UI appears | building block `external-access` |
| Tones, speech and notifications | native Web Audio, Web Speech and Notifications, one composable (`useCues`) on the signals of the base | when one of the account's jobs ended, each only when the account turns it on (`ui.sounds`, `ui.speech`, `ui.notifications`, off by default); the notification only while the page is hidden | building block `feedback` |

**Interface components** (`frontend/src/components/`): each wraps one of Tabler's parts (UI-06, UI-07). Views and
program code use the component, never the part's classes.

| Component | Tabler's part | Rule of use |
| --- | --- | --- |
| `PageHeader` | `page-header`: pretitle, title, actions in a `btn-list` | the head of every view, its one `<h1>` |
| `StatCard` | card with `subheader` and a large figure | a figure of the status or a metric; a sparkline in its slot `chart` |
| `StatusDot`, `StatusBadge` | `status-dot`, badge `bg-*-lt` | a state: jobs, worker, connection, roles, tags; the text says it, the color only repeats it |
| `EmptyState` | `empty` | every list or view without content, never a blank space |
| `StepsBar` | `steps` | a process in order: setup, two-factor setup, restore |
| `TimelineList` | `timeline` | what happened, newest first: audit, events, the course of a job |
| `KeyValueGrid` | `datagrid` | facts as name and value: "About", job details, system profile |
| `TileCard` | `card-status-top` and `-start`, `ribbon`, `card-link` | a card that needs attention, is new, or leads to a view |
| `InitialsAvatar`, `AvatarStack` | `avatar`, `avatar-list-stacked` | accounts |
| `ComboBox` | BootstrapVueNext's `BAutocomplete` with Tabler's tags | a choice from many, one value or several as chips; a single choice that may stay empty offers an option for that |
| `SkeletonLines` | Bootstrap's placeholders | the loading state of page content |

Tabler's styles for forms, tables (`card-table`, `table-vcenter`), `kbd`, `hr-text`, `markdown` and the theme switch
(`switch-icon`) apply to BootstrapVueNext's components and to plain elements; they need no component.

The exact versions are in `targets.toml` and the lock files; the package changes only with a standards release.

**Why.** One table answers "which tool, and when" for every purpose without searching, and the "not for" column ends
the overlaps before they start. Base and building block tell the agent what is always there and what may be pruned.

**Rejected alternatives.** "A list of tools without rules": the overlap between tools (Fuse.js and server search,
TanStack Table and a plain table) would be decided anew in every session. "Everything as base": every program would
carry drag and drop, a dashboard and a service worker it never uses.

**Applies when.** Always; before any tool is chosen.

---

## STK-03 Base and building blocks; the workbench proves every tool

**Rule.** Every tool of the package is shipped and tested; every tool with a visible part has a section in the
workbench (UI-12) showing it with its rule of use, and is tested there (CSP, keyboard, labels, contrast in light and
dark). The template's own pages use the base and, where it fits, building blocks (`two-factor` at sign-in and in the
account, `external-access` in the administration, `feedback` on the account's page); the blocks by need (`sortable`,
`dashboard`, `panes`, `user-secrets`) are shown only in the workbench until a program uses them. In planning, the asked blocks follow
the user's answers and the agent lists the blocks by need the program's functions call for (`building_blocks`, PLN-05,
BLK-04); the setup step removes the others (SET-03), and the closing milestone removes those that turned out unused
(FIN-06), each with its code, workbench section, tests, packages and lock entries. A building block needed later is
restored (BLK-05), never replaced by another tool.

**Why.** A tool that is shipped but not tested breaks unnoticed; the workbench makes every tool visible and tested
even when the template's pages do not need it. Pruning keeps the finished program free of what it does not use.

**Rejected alternatives.** "Recommend tools without shipping them": they would be untested, and every project would
integrate them differently. "Keep every building block in every program": unused code still has to be understood,
secured and updated.

**Applies when.** Planning, the setup step, the build and the closing milestone.

---

## STK-04 Rules that apply to every tool of the interface

**Rule.**

- **Native first:** a browser API or native element comes before a library (inputs, `Intl`, scrollbars, clipboard
  through VueUse, Web Audio).
- **The DOM belongs to Vue:** no library changes DOM that Vue renders. There are exactly two exceptions, each inside
  one wrapper component: the GridStack wrapper owns the tile frames while Vue renders their content, and the Swagger
  UI wrapper of `external-access` lets Swagger UI (built with React) render the API reference (UI-18). No other
  library and no other place gets such an exception.
- **State has fixed places:** server state in Pinia Colada, interface state in Pinia, device comfort in `useStorage`,
  user preferences on the server. No program data is kept in the browser; the service worker of `installable-app`
  keeps only the app's shell.
- **Motion** respects `prefers-reduced-motion`.
- **TypeScript is the language of the interface:** all logic in `<script setup lang="ts">` and composables.
- Every tool works under the strict CSP of SEC-08 without loosening it.

**Why.** These rules make the tools work together: one owner of the DOM, one owner of each kind of state, one source
of the look. Without them, every tool would bring its own habits.

**Rejected alternatives.** "Let each tool work its own way": libraries that touch Vue's DOM or keep their own copy of
server state produce bugs that are hard to find.

---

## STK-05 No alternative to a package tool, not even on request

**Rule.** For a purpose of the package, no other tool is used, even when the user explicitly asks for one. The agent
explains the package and the tool that covers the wish, shows how the wish is met with it, and says openly that
Aquarium is not the right template if the user insists on the other tool. This rule is not loosened in a project: the
solution ladder (PRI-04), the fourth option (PRI-05) and loosening in the user's copy (PRI-06) do not apply to it.

**Why.** The package is the reason the template exists. If every wish could replace a package tool, programs would
drift apart again, the tests of the template would cover nothing, and every later standards update would break.

**Rejected alternatives.** "Follow the user's wish with an ADR": one exception per project is enough to end the single
way. "Hide the alternative": the user deserves an honest answer, including that another template may suit them better.

**Applies when.** Always; whenever a tool for a purpose of the package is requested or considered.

---

## STK-06 Extending beyond the package

**Rule.** What the package does not cover, or covers only at an unreasonable effort (PRI-07), the agent adds freely,
without recommendation from the template. Extending is wanted: a program may get every function that fits the rules
(a calendar, a map, a guided tour, a moment of celebration and many more), also as an extension of the base itself.
Five things hold for every addition:

1. **The base first.** Whatever the base can do is built with it (tokens, texts, components, the generated client,
   jobs, charts, `transfer`, the workbench), never beside it and never a second time. The agent checks the purpose
   table (STK-02): is the purpose covered, possibly by a pruned building block (then it is restored, BLK-05)?
2. **Packages before custom code (STK-08).** Before writing code of its own the agent searches widely for finished tools
   and packages and weighs several candidates by the selection rules below. Custom code is written only where a limit of
   STK-08 is proven and recorded. A finished package that does the task with a weakness is still taken, and the weakness
   is closed with code around it rather than written again: the program's own `Disk` for diskcache (SEC-04), a lock
   around cachetools. The package itself is changed where STK-08 calls for it.
3. **Nothing twice.** An addition brings no second tool for a purpose of the package, not through its dependencies
   either (a second library for motion, dates, charts or HTTP). Such a candidate is dropped, or bound in so that it
   uses what is there. A blocked tool is never chosen (STK-07).
   - **Libraries with their own HTTP client.** A domain or protocol library (such as a weather, calendar or device SDK)
     that brings its own HTTP client internally does not introduce a second HTTP client for the program: the program
     never imports that internal client (`requests`, `urllib3`, `httpx`, `aiohttp` …) itself (STK-07, UI-20), except
     through the three platform bridges of the one way out:
     - `httpx2_transport` and `httpx2_async_transport` in `app.platform.outgoing` (the only file importing `httpx2`)
       for libraries built on `httpx2`;
     - `RequestsAdapter` in `app.platform.outgoing_requests` (the only file importing `requests`) for libraries that
       expose a `requests.Session` (mount on `"https://"` and `"http://"`, for example a library that keeps it on
       `client.connection.session`);
     - `HttpxTransport` and `AsyncHttpxTransport` in `app.platform.outgoing_httpx` (the only file importing classic
       `httpx`, imported only by module adapters whose library brings `httpx` into the runtime image and by the WebDAV
       adapter of the file gateway, through `routed_client`; with `httpx`,
       client-level `verify`, `cert` and `proxy` options do not take effect when a custom `transport=` is set, so
       `Outgoing`'s checks always apply).
     All three route through `Outgoing.relay`, so host checks, time limits, 10 MiB buffering / job-only streaming,
     certificate verification, secret masking, logging and idempotent retries apply automatically. Only when a library
     cannot take one of these transports (`aiohttp`, module-level `requests.get`/`post` calls without a `Session`,
     global `urllib` openers, gRPC, WebSockets), encapsulate it inside a single adapter behind a module port (item 4,
     ARC-06) and record an ADR (item 5) enforcing the same boundaries of UI-20 that the library allows: host checked
     through `outgoing` beforehand (no loopback, link-local or metadata addresses), explicit timeouts, certificate
     verification always on (never `verify=False`), no proxy or `.netrc` from the environment, secrets registered in
     `SecretRegistry` (LOG-11), and retries only where idempotent; any boundary the library cannot enforce is named
     openly in the ADR and under "Known limits" in `docs/security.md`. The SFTP adapter of the file gateway
     (`sftp.py`, asyncssh and sshfs) is such a case (UI-20).
4. **Clean integration.** Exactly one wrapper knows the tool and translates between it and the program's standard
   language: a component or composable in the interface, an adapter behind a port in the backend (ARC-06), a wrapper of the tool runner for an external program (SEC-02). The addition
   takes its colors, sizes and motion from the tokens, its texts from the i18n files, gets a workbench section when
   it has a visible part, and tests. It enters the project like any other tool: as a package in a lock file, or as a
   program with its SHA-256 in `targets.toml` (PRI-15, REL-02, REL-03), so that the SBOM names it; it follows STK-04.
5. **The record.** An ADR holds the purpose, why no package tool covers it (with the estimated effort when it is a
   question of effort), the candidates and how they were weighed, the license class (LIC-02), and the consequences
   for architectures, image size and maintenance. Tool and rule of use go into the project's purpose table in
   `docs/architecture.md`, so that the next agent uses it the same way.

**Selection rules.** Every candidate is weighed by the same points:

| Point | What is checked |
| --- | --- |
| Native first | a browser API, a native element, the standard library or the base does it already (STK-04) |
| License | its class (LIC-02); weak copyleft, AGPL and anything not open source only after the user's explicit decision |
| Maintenance | recent releases, answered issues, no abandoned project |
| Platforms | x86-64 and ARM64, and the Python version of the image |
| CSP | it works under the strict CSP of SEC-08, without inline scripts or styles and without `eval` |
| Offline | everything is served from the image; the tool loads nothing from a CDN or another host |
| Size | its weight with its whole dependency tree; in the interface a chunk of its own, loaded on use |
| Accessibility | keyboard, names and contrast can meet UI-14 |
| Overlap | none with the package, also not through its dependencies (item 3) |
| Data | where it keeps anything follows DAT-01 and the data map |

A further part of Tabler is no new tool: its line goes into `frontend/src/styles/_tabler.scss`, the agent wraps it in
a component with a workbench section and a test, and adds the component with its rule of use to the project's
purpose table (UI-06). No other library is added for a pattern that Tabler has.

**Why.** No template can foresee every program's needs. Free extension within fixed rules keeps agents able to build
what is needed, while the record keeps the extension visible and consistent. Rules of selection serve every program;
a list of tools would fit only the programs its authors had in mind.

**Rejected alternatives.** "A list of recommended additions": recommended but untested tools would become a second
package without its guarantees. "Let the user pick among the candidates": the user would decide on tools they cannot
judge; the rules and the ADR make the agent's choice reviewable; only a user who chose expert mode is asked, with a
recommendation (AUT-01). "Take the first tool that works": only weighing several
shows the overlap, the license and the weight before the tool is in the lock file. "Write everything by hand": a
maintained tool is tested by many, custom code for a solved problem by this program alone. "Import a protocol library's
bundled HTTP client (such as `requests`) in other adapters": that introduces a second HTTP client and bypasses
`outgoing` (STK-07, UI-20).

**Applies when.** Planning and the build, whenever a need is not covered by the package.

---

## STK-07 Blocked tools and their test

**Rule.** Only tools that cause a real problem are blocked: (1) a second tool for a purpose of the package, (2) a tool
that breaks security, the CSP or the architecture, (3) a tool with a license problem. The list lives in
`config/build/blocked.toml` with the reason for each entry; a structural test checks what the program uses directly
against it (the imports in `src/`, `scripts/` and `tests/`, the dependencies in `frontend/package.json`, the import
paths in the interface's sources, and the attributes in its components and in the Django templates) and names the
reason and the package tool on a hit. A blocked tool that comes only as a dependency of a package tool (Starlette
under the MCP SDK, `@popperjs/core` under Tabler) is no hit; the program never imports it itself. Uvicorn, which the
MCP SDK requires, is not even installed: an override in `pyproject.toml` keeps it out of `uv.lock` (MCP-05).

| Reason | Tools |
| --- | --- |
| styling or components twice | Bulma, Tailwind, Pico, Element Plus, Naive UI, Vuetify, Quasar, PrimeVue, Oruga, Buefy, Headless UI, Shoelace and Web Awesome, Bootstrap's JavaScript (`data-bs-*`), `@popperjs/core`, the package `bootstrap` (Tabler ships its own), Tabler's JavaScript (`@tabler/core/dist/js`), Tabler Icons (`@tabler/icons`, `-vue`, `-webfont`), Tabler's extra stylesheets (`tabler-vendors`, `-flags`, `-payments`, `-socials`, `-themes`, `-props`, `-marketing`) and theme attributes (`data-bs-theme-primary`, `-base`, `-radius`, `-font`), Font Awesome, Bootstrap Icons |
| data, API or forms twice | axios, ky, vue-i18n, pinia-plugin-persistedstate, FormKit, vee-validate, Inertia, Django Ninja, Django REST Framework, `djangorestframework-api-key`, openapi-typescript |
| interface twice | Chart.js, ApexCharts, Unovis, vue-sonner, Vue Toastification, Notivue, SweetAlert2, hotkeys.js, vue-draggable-plus, grid-layout-plus |
| jobs or schedules twice | Celery, Huey, django-q2, RQ, Dramatiq, APScheduler, schedule, django-tasks, django-tasks-db |
| server twice | Waitress, Gunicorn, Uvicorn, Flask, FastAPI |
| HTTP client twice | requests, httpx (the old one), aiohttp, urllib3 directly, pycurl, treq |
| security or architecture | Redis and Valkey, Django Channels, Centrifugo, django-cors-headers, django-csp, django-allauth, django-two-factor-auth, Django's admin with Unfold or Jazzmin, django-lifecycle, unplugin auto-import and components, Dexie or IndexedDB for program data |
| license | Shepherd.js (AGPL-3.0) |

Everything not on the list is open to STK-06.

**Why.** A short list of real conflicts protects the package without taking away the freedom to extend it. The test
makes the list a gate instead of a hope.

**Rejected alternatives.** "Block everything not in the package": agents could no longer build what no template
foresees. "No list of blocked tools, rely on review": one overlooked dependency is enough to start a second way.

**Applies when.** Always; the test runs in every gate.

---

## STK-08 Packages before custom code, with fixed limits

**Rule.** A problem that others have solved is solved with their package, not with custom code. Custom code is written
only where a fixed limit below is proven. This holds for every general task: formats, parsers, protocols, algorithms,
dates, retries, caching, validation, file handling, a widget, a chart. The program's own business rules are no such
task: only the program can have them. Aquarium's own parts (the base, its building blocks, Aquarium Core) are a package
for the program: delivered and tested, used as their rules say, never replaced (STK-01, STK-05) and not examined again
by this rule.

**A tie goes to the package.** That custom code would be "just as good", or that the package gives no more than custom
code would, is never a reason for custom code.

The order, always:

1. **What the program already has:** an existing mechanism, a package tool, a building block (STK-01, STK-02, BLK-05).
2. **The standard library, Django, Vue, the browser** (STK-04): they are packages too, and the first ones.
3. **A finished package or program**, searched widely: the registries (PyPI, npm, the Debian snapshot), the code hosts
   (GitHub, GitLab, Codeberg, SourceForge), the packages of the Linux distributions and the authors' own pages. At least
   two candidates are weighed by the selection rules of STK-06. The best one is taken and **made to fit**: a wrapper,
   glue code, a translation of names and values, an adapter behind a port, configuration, also when that costs
   considerably more code and time than writing the function would. A weakness is closed around the package first; where
   that does not work, costs far more, or is impossible, the package itself is changed (below). A package that is only
   on a code host enters as an archive with its checksum (REL-03).
4. **Custom code,** only when one of these limits is proven:

| Limit | When it holds | Evidence in the ADR |
| --- | --- | --- |
| **None exists** | the wide search of step 3 finds no package or program for the task | where and with which terms it was searched, what was found and why it is not for this task |
| **Unsuitable** | every candidate misses the core of the task, and neither a wrapper, glue or adaptation around it nor a change inside it can add the missing part | per candidate: what it does, what the task needs, why the gap cannot be closed (documentation, a test, a playground experiment, PLN-20) |
| **Out of proportion** | at least one of the three criteria below is proven | the criterion, with sizes, the list of internals touched, or the dependency tree and its measurements |
| **Harm elsewhere** | the package would break something that matters more: a security finding, a second tool for a purpose of the package (STK-05), a blocked tool (STK-07), the CSP, the architecture or a data world (ARC-14), no wheels for both architectures or for the image's Python (QUA-01), memory or start time of its own beyond the limits of the processes, a vulnerability nobody fixes | the problem, where it shows, and the measurement or source that proves it |
| **Excluded** by license or rule | its license class is not allowed or not chosen by the user (LIC-02, PRI-08), or a fixed rule excludes it | the license or the rule |

**Out of proportion** holds only when at least one of these criteria is proven; a vague "fitting costs far more" is
never enough:

1. **Code and complexity.** The wrapper, glue and workaround code is demonstrably larger or more complex than custom
   code with its tests for the same task, **and** the glue already does the core of the task, so that the package is
   left an empty shell. Larger glue alone is not enough while the package still does the core.
2. **Fragile interventions.** Fitting it needs private internals of the package (monkey patching, undocumented
   interfaces, private attributes), so that later updates easily break the behavior, **and** a clean, isolated change
   inside the package (below) is not possible.
3. **Extreme dependency weight.** Dependencies are accepted as such: many of them are no reason. It becomes out of
   proportion only when a tiny, narrowly bounded part of the task would pull in a foreign heavyweight (a whole other
   framework, an additional runtime, a native build chain, image growth in the hundreds of megabytes), or when its
   transitive dependencies break the project's rules (a license not allowed, known vulnerabilities, the memory or start
   time limits of the processes).

Never a reason for custom code: fewer lines, fewer dependencies as such, habit, taste, popularity, "I can write it
quickly", "custom code would be just as good", speed assumed without a measurement, and the age of a package alone (a
finished package that still does its task is finished, not dead).

**A detour beats a shortcut.** If the choice is between a detour that keeps a package (a translation layer, a wrapper
around an awkward interface, a format converted before and after) and a shortcut with custom code, the detour is taken.
The glue stays in the wrapper; the rest of the program sees the program's own interface (ARC-06).

**A change inside a package.** A weakness or a bug is closed around the package first (wrapper, adapter,
configuration, translation layer). The package itself is changed when one of these holds:

- the fix around it does not solve the problem, or not reliably;
- the fix around it would take far more effort or code than the change inside, or hang on private internals;
- the problem can only be solved inside the package.

The change, a targeted patch or a fork, meets all of these conditions:

1. The package's license clearly allows changing and redistributing it (LIC-02). Otherwise the package stays
   unchanged, and another way is taken.
2. The change is minimal and isolated in one place: one patch file in `config/build/patches/<package>-<version>.patch`
   (or one fork with the change as its only commits), applied to the unchanged upstream source in a disposable
   container; the result is archived as a self-provided package with its checksum, its license and a note of the change
   and comes only from the toolchain of the program's own release (REL-03), with a local version label
   (`1.4.2+patched.1`). A test fails without the change. Never edits spread through an installed package, never a copy
   of the package's code inside the program.
3. An ADR records the problem, which of the three reasons holds and why, the change, and the condition to return to the
   unchanged package; `docs/build.md` lists it.
4. If the upstream project is still maintained, the agent checks whether the change can be offered upstream as a pull
   request; the user sends it (GIT-10). Once upstream has it, the program returns to the unchanged package.

Before custom code is chosen because a gap could only be closed inside the package, such a change is weighed
against the custom code; the change inside wins unless it fails a condition above.

**Existing custom code.** Custom code that was written because no package existed is not examined again at routine
updates. It is examined for a finished package only on one of these occasions: it must be extended or rebuilt for a
business reason anyway; maintenance, stability or security problems appear in it; or a planned major upgrade of the
program is due. Even then working custom code is replaced only when the new package is demonstrably mature, meets every
rule of the project and noticeably lowers the long-term maintenance load.

**Who decides.** The agent searches, weighs, chooses and builds; that is an expert question with this rule (PRI-09).
In autonomous and guided mode it decides itself which package it takes, how it fits or fixes it, whether it changes
it inside and whether it writes custom code, and records each case. Only in expert mode it asks the user these technical
questions, bundled and with its recommendation (AUT-01). In every mode a license question is W3, and a package that
changes the plan or the image significantly is W5 (AUT-02). Every case of custom code and every change inside a package
gets its ADR with the evidence.

**Why.** A maintained package is tested by many users, knows the edge cases of its format or protocol, and is kept
current by others; custom code for a solved problem is tested by this program alone and maintained by nobody else. Glue
around a good package is cheaper over the program's life than a second implementation of the package, and a small,
isolated patch to a package that does 95% of the work is cheaper than rebuilding it. The limits keep the rule honest
and give later agents hard criteria: a package that cannot do the task, empties into a shell of glue, hangs on private
internals, drags in a heavyweight or breaks something more important is not forced in. Stable custom code is left alone,
because replacing working code is a risk of its own.

**Rejected alternatives.** "Custom code when a few lines do it": a few lines become a module with its own bugs, and the
package that handles the edge cases is never looked at again. "The standard library or custom code first, packages only
for large tasks": that is how programs grow their own date parsers, retry loops and CSV dialects. "Packages always,
whatever it costs": a package that breaks security, the architecture or a license is worse than custom code, so the
limits "harm elsewhere" and "excluded" are fixed. "Never change a package inside": a bug in one place of an otherwise
good package would force a whole rebuild. "Change a package only when no wrapper can technically solve it": a large,
fragile workaround then has to be built and kept, although a few changed lines would do. "Patch packages freely":
scattered edits break silently at the next update, so a change inside is isolated, licensed, recorded and offered
upstream. "Examine custom code at every update": it unsettles stable code for no gain. "Let the agent judge without
evidence": "unsuitable" and "out of proportion" are then just preferences; the criteria and the ADR make them checkable.

**Applies when.** Planning and the build, before writing any code for a general task or changing a package; when
existing custom code is extended, causes problems or a major upgrade is planned.
