# The package (STK)

Aquarium delivers one package: for every purpose exactly one tool, shipped, tested and given a fixed rule of use. This
file holds the package, its purpose table, how tools are used, extended and blocked. Load this file in every phase,
and always before choosing, adding or replacing a tool, library, framework or package.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## STK-01 One way: the package gives one tool per purpose

**Rule.** For every purpose in the purpose table (STK-02) the template ships exactly one tool. A program uses only what
it needs, but whatever it needs for a purpose in the table comes from the package, used by its rule of use. There is
never a second tool for the same purpose, and never a second way inside a tool (for example API calls only through the
generated client, styles only through the stylesheet and the tokens, background work only as a job). What the package
does not cover is added freely by the rules of STK-06.

**Why.** Programs built by different sessions and different agents stay alike: every agent finds the same tools in the
same places, every review knows what to expect, and the template tests every tool once for all projects. Two tools for
one purpose mean two patterns, two sets of failure modes and twice the maintenance.

**Rejected alternatives.** "The agent picks the best tool per project": projects drift apart and end up with three
HTTP clients. "A fixed tool list without rules of use": overlapping tools would still be used side by side for the same
case.

**Applies when.** Always.

---

## STK-02 The purpose table

**Rule.** Every tool of the package has one row: purpose, tool, rule of use (when it is used), not for (when it is
explicitly not used), and kind: **base** (always present, never pruned) or a **building block** (shipped and tested,
removed when the program does not use it; BLK-02, STK-03). Every tool has tests, and every tool of the interface with
a visible part a section in the workbench (UI-12).

**Operation and backend**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Program type | web interface, CLI, HTTP API and MCP (UI-01) | always; there are no CLI-only programs | base |
| Base image and runtime | `debian:13-slim` by digest, Python from python-build-standalone (CTR-02, CTR-03) | missing system parts as Debian packages from a fixed snapshot (CTR-05) | base |
| Packages | uv for Python (`uv.lock`), npm for the frontend (`package-lock.json`), each with checksums and 5 days of waiting time (CTR-05, REL-02) | add, update and remove only with them, in the dev container; never pip | base |
| Processes | one container; `serve` is PID 1 and supervises the web server and the worker process (UI-02) | the processes talk only through the database | base |
| HTTP server | Granian (WSGI) (UI-02) | 2–4 workers by measured cores, up to 32 threads each | base |
| Web framework | Django (UI-04) | its ORM only for accounts, sessions and sign-in protection | base |
| Static files | WhiteNoise, with Brotli and gzip copies written at build (`scripts/vue.py build`, the image's `build` stage) | hashed names `immutable`, `index.html` `no-store` (UI-10); never compressed per request | base |
| Commands | the command catalog (CLI-02) | single source for CLI, API, MCP, schedules and the command palette | base |
| HTTP API | generated from the catalog, `/api/v1/`, OpenAPI (UI-18) | long-running commands are jobs | base |
| Generated code | own generator from the catalog: OpenAPI, TypeScript types, client, Zod schemas, query keys (UI-18) | not for hand-written endpoints without schema | base |
| Live updates | polling with `after` and ETag/304 through Pinia Colada (UI-02, UI-08) | no Server-Sent Events, no WebSockets | base |
| AI agents | MCP from the catalog (MCP-01) | never password or two-factor commands | base |
| Background work | own job system, queue in SQLite, every job a child process (DAT-10); Django Tasks (`@task`) as the API in program code | fair slots by the container's offer, retries, time limit; no setting for how many | base |
| Items of a job at a time | `adaptive-concurrency`'s `Controller` behind `platform/parallel.py` (DAT-11) | only the decision; pool, order and progress stay the program's | building block `parallel` |
| Schedules | own clock loop in the worker process, `croniter` only in `platform/cron.py` | cron string plus short forms | base |
| Job load | `psutil` in the adapter of the job processes, imported only by the worker that measures | share of a core and memory per job | base |
| Internal data | SQLite (`core.sqlite` for the frame, `program.sqlite` for the modules' own data, DAT-03) through Django's ORM, migrations per app (DAT-04, DAT-14) | the program's own information first in the database | base |
| Other files on `/config` | `ConfigFiles` (`platform/config_files.py`), the one writer of `/config` (DAT-05, ARC-14) | atomic, relative paths, never through a symbolic link, free space checked | base |
| Working files | the file arm (`platform/file_arm/`): fsspec for reading, listing, moving and removing, boltons' `AtomicSaver` for writing, pathvalidate for names (ARC-14) | `/data` and the external paths only through `FileArea`; the packages nowhere else | base |
| External database | SQLAlchemy 2 (ORM for the own database, Core with reflection for a foreign one), Alembic, `psycopg` 3 on Debian's `libpq5` (DAT-13) | PostgreSQL; only in `platform/external_db/` and `adapters/sql_*.py`; silent without `DB_HOST` | building block `external-db` |
| Retries on the way out | `stamina` (file arm, database arm) | growing waits with a limit, then an error after ARC-09 | base |
| Backup signature | Ed25519 from `cryptography` (BAK-03) | the key never in a backup | base |
| Caches | Django's cache framework: `LocMemCache` per process, a SQLite file in `/tmp` per container, JSON files in `/config/cache` (DAT-18) | copies only, never pickled; kept current by versions | base |
| Document-like program information | TinyDB (DAT-07) | one writing path under a file lock | building block `tinydb` |
| Reference data | reference database from CSV seeds (DAT-09) | – | building block `reference-db` |
| Configuration | files in JSON, YAML and XML, TOML for the build (FMT) | values may be loaded into the database at start | base |
| Passwords | Django (scrypt), catalog commands with secret arguments (SEC-09) | never through MCP, only in a `POST` body | base |
| Two-factor sign-in | TOTP of its own, QR code with `segno` (SEC-09) | the user decides in planning | building block `two-factor` |
| Backup | `backup`, schedule as a preset entry (BAK) | internal data; working data only on request | base |
| Measuring | `/metrics`, `dir metric`, the Core Web Vitals of the app with `web-vitals`, load test in the full gate | the browser reports fixed names only (LOG-13) | base |
| Tests | pytest, Hypothesis, Vitest with MSW, Playwright, mutmut (QUA-09) | – | base |

**Interface**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Islands | Vue islands of their own bundle on Tabler's centred page, framed by Django (UI-03) | only setup, sign-in (with the two-factor step) and signed out; the app's components, no other code of the app, never htmx | base |
| Server pages | Django templates on Tabler's centred page and **htmx, always** (UI-03) | only the error pages 400, 403, 404, 405, 500 and the maintenance page 503, from memory without database or session | base |
| Program interface | Vue 3, TypeScript, Vue Router with typed routes, Pinia (UI-05) | Pinia only for interface state | base |
| Build | Vite (UI-10) | hashed names and manifest; `dev` with hot reload in development | base |
| Styling | Tabler's Sass with the Bootstrap 5.3 it ships, tokens from `ui.json` at build (UI-06, UI-11) | only the parts in `frontend/src/styles/_tabler.scss`; never Tabler's or Bootstrap's JavaScript, Tabler's icons, extra stylesheets or theme settings; utilities only for spacing, alignment and grid | base |
| Modern finish | the modern layer `frontend/src/styles/_modern.scss` on tokens (UI-11): glass, lifting and pressing, gradient frame, shimmer, dot grid, stacked toasts | an effect it lacks comes in by STK-06: built on tokens in a partial of the program's own, else the smallest maintained tool | base |
| Layout | Tabler's vertical sidebar, header, page header and body and footer as the app's frame (`frontend/src/app/frame/`); every view starts with `PageHeader` | no other of Tabler's layouts | base |
| Fonts | Geist and Geist Mono through `@fontsource-variable`, Latin only, built into the stylesheet | the template's default: the agent asks in the design phase (PLN-16), and another font replaces it self-hosted, with a free licence, only the needed character sets, named in the tokens and shown in the workbench; never a font service | base |
| Components | BootstrapVueNext (UI-07); the template's own components on Tabler's parts, in the table below | own components only where neither has one | base |
| Upload and download | the module `transfer` on the server: uploads in pieces after the tus protocol, downloads as streams with `Range`, each for a purpose a module registers (DAT-01); `tus-js-client` only in `frontend/src/transfer/upload.ts`, with `UploadZone` and `DownloadButton` | every file the browser sends or receives, also a small one; never `request.FILES`, `FileResponse` or `StreamingHttpResponse` outside `entrypoints/web/transfer.py` (structural tests) | base |
| Server state | Pinia Colada over the generated client (UI-08) | no hand-written `fetch`, no axios | base |
| Forms | own `useForm` with Zod 4, schemas generated from the catalog (UI-08) | the server stays authoritative | base |
| Data tables | TanStack Table | every interactive table; plain display stays `<table>` | base |
| Long lists | TanStack Virtual | from about 200 rows, and log views | base |
| Search in the browser | Fuse.js | only small lists already loaded (command palette, `ComboBox`, navigation, settings); data search on the server | base |
| Behaviour | VueUse 14.2 `core`; `integrations` only for `useSortable` and what BootstrapVueNext needs (UI-09) | `useFetch`, `useAxios`, `useEventSource` never; `useStorage` only for device comfort | base |
| Code and longer text | CodeMirror 6 in the own `CodeEditor` (JSON, YAML, Markdown, Python, SQL, TOML, Shell, each loaded on use), `DiffView` with `@codemirror/merge`, `WordDiff` with jsdiff | only for reading where a value is code (arguments, answers, configuration) or for a value that is code; Tab leaves the editor; no other editor or diff package | base |
| Password strength | zxcvbn-ts with the common and German dictionaries, loaded on use (`PasswordStrength`) | a hint while one types; the server's password rules decide | base |
| Motion | AutoAnimate for lists; CSS for a single element (Vue `<Transition>` to fade in and out, a change of colour or opacity, lifting and pressing on `ease-spring`); motion-v (`frontend/src/components/motion.ts`) only for motion on the spring: an element that comes and goes moving (`AnimatePresence` with `exit`), or is pulled and springs back; Number-Flow for a changing figure (`StatCard`, the numbers of a sentence with `RollingText`, the counts of the event filter) | off with `prefers-reduced-motion` (`MotionConfig` around the app); never motion-v's `mode="popLayout"` or `AnimateView`, which write a `<style>` element | base |
| Icons | `@lucide/vue`; `icons.svg` and `{% icon %}` on the error and maintenance pages | the only icon set | base |
| Texts | i18n JSON, `GET /api/v1/texts`, own `t()` with `Intl` (UI-15) | no second translation system | base |
| Feedback and confirmation | `notify()` on BootstrapVueNext toasts, `confirm()` with the dry-run preview (UI-07) | no toast or dialog library | base |
| Keyboard navigation | command palette (Ctrl+K) from the views of the router, the catalog's commands they offer and the frame's actions, filtered by permission; shortcuts registered in one place, help with `?` | a command with arguments opens its view, the palette never runs it | base |
| Theme | light, dark or system per account, stored on the server (`set ui.theme … --user`), `data-bs-theme` on `<html>` | without a choice the device's setting | base |
| Connection and new versions | the notice "no connection, reconnecting" while `/health` does not answer, and "new version, reload" when the session reports another version | never an automatic reload | base |
| Tabs in step | a `BroadcastChannel` between the app's tabs of one browser (UI-05) | signing out and a changed preference reach the other tabs at once; a browser without it keeps the poll | base |
| Loading state | skeletons: `SkeletonLines` on Bootstrap's placeholders | no spinners for page content | base |
| Avatars | initials on a colour of the palette of `ui.json`: `InitialsAvatar`, `AvatarStack` | no pictures | base |
| Installable app | web app manifest with icons and shortcuts; service worker from vite-plugin-pwa (Workbox) | only the app's shell: the build's files, and the page from the server first (its CSP nonce), the last one kept for offline; never API, sign-in or error pages; a new version on the user's reload; no Web Push; no second service worker | building block `installable-app` |
| Date, time, colour, range input | native `<input>` elements | no picker library | base |
| Contrast | measured in the browser over the workbench, WCAG's ratio and APCA's Lc with Color.js; start check of `ui.json` (UI-14) | WCAG is the gate, APCA advises | base |
| Workbench | the style guide `/app/styleguide`, only in a development build, with its data from `GET /api/v1/workbench` (UI-12) | never in the image's bundle | base |
| Demo data | Faker with a fixed seed and reference date, development only (UI-12) | only for the workbench's examples and tests; never in program code or the image | base |
| Charts | Apache ECharts with vue-echarts | every chart | building block `charts` |
| Putting a list in order | `SortableList` on `useSortable` with SortableJS: dragged by a handle, the same with Space and the arrow keys, every step announced (UI-14) | an order the user decides that matters; not for sorting by a column, which is the table's | building block `sortable` |
| Arrangeable dashboard | GridStack inside one wrapper component | layout per user on the server | building block `dashboard` |
| Resizable panes | splitpanes | list and detail, log and controls | building block `panes` |
| Log and output view | ansi_up inside TanStack Virtual | display only, never an interactive shell | building block `logview` |
| API reference | Swagger UI inside one wrapper component on the administration page "API" (UI-18) | administrators only; read-only in operation, "Try it out" in development mode; the only place Swagger UI appears | building block `api-docs` |
| Guided tour | driver.js | the tour after setup | building block `tour` |
| Moment of success | canvas-confetti | only at the end of long actions the user started; off with reduced motion | building block `confetti` |
| Sounds and speech | native Web Audio and Speech, one composable | opt-in per user, off by default | building block `feedback` |

**Interface components** (`frontend/src/components/`): each wraps one of Tabler's parts (UI-06, UI-07). Views and
program code use the component, never the part's classes.

| Component | Tabler's part | Rule of use |
| --- | --- | --- |
| `PageHeader` | `page-header`: pretitle, title, actions in a `btn-list` | the head of every view, its one `<h1>` |
| `StatCard` | card with `subheader` and a large figure | a figure of the status or a metric; a sparkline in its slot `chart` (block `charts`) |
| `StatusDot`, `StatusBadge` | `status-dot`, badge `bg-*-lt` | a state: jobs, worker, connection, roles, tags; the text says it, the colour only repeats it |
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
carry charts, drag and drop and a dashboard it never uses.

**Applies when.** Always; before any tool is chosen.

---

## STK-03 Base and building blocks; the workbench proves every tool

**Rule.** Every tool of the package is shipped and tested; every tool with a visible part has a section in the
workbench (UI-12) showing it with its rule of use, and is tested there (CSP, keyboard, labels, contrast in light and dark). The template's own pages use the base and,
where it fits, building blocks (`charts` on the status page, `tour` and `confetti` after setup, `two-factor` at
sign-in, `logview` for job output). In planning, the agent records which building blocks the program needs
(`building_blocks`, PLN-05); the setup step removes the others (SET-03), and the closing milestone removes those that
turned out unused (FIN-06), each with its code, workbench section, tests, packages and lock entries. A building block
needed later is restored (BLK-05), never replaced by another tool.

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
  one wrapper component: the GridStack wrapper owns the tile frames while Vue renders their content, and the Swagger UI
  wrapper of `api-docs` lets Swagger UI (built with React) render the API reference (UI-18). No other library and no
  other place gets such an exception.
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

**Applies when.** Always.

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
without recommendation from the template:

1. It checks the purpose table: is the purpose covered, possibly by a pruned building block (then it is restored)?
2. It chooses the smallest maintained tool that fits (PRI-12), never a blocked tool (STK-07).
3. It records an ADR: the purpose, why no package tool covers it (with the estimated effort when it is a question of
   effort), the license class (LIC-02), the consequences for architectures, image size and maintenance.
4. The tool enters the project like any other: as a package in a lock file, or as a program with its SHA-256 in
   `targets.toml` (PRI-15, REL-02, REL-03); it follows STK-04.
5. Tool and rule of use go into the project's purpose table in `docs/architecture.md`, so the next agent uses it the
   same way.

A further part of Tabler is no new tool: its line goes into `frontend/src/styles/_tabler.scss`, the agent wraps it in
a component with a workbench section and a test, and adds the component with its rule of use to the project's
purpose table (UI-06). No other library is added for a pattern that Tabler has.

**Why.** No template can foresee every program's needs. Free extension within fixed rules keeps agents able to build
what is needed, while the record keeps the extension visible and consistent.

**Rejected alternatives.** "A list of recommended additions": recommended but untested tools would become a second
package without its guarantees. "Ask the user for every addition": the user would decide on tools they cannot judge;
the rules and the ADR make the agent's choice reviewable.

**Applies when.** Planning and the build, whenever a need is not covered by the package.

---

## STK-07 Blocked tools and their test

**Rule.** Only tools that cause a real problem are blocked: (1) a second tool for a purpose of the package, (2) a tool
that breaks security, the CSP or the architecture, (3) a tool with a license problem. The list lives in
`config/build/blocked.toml` with the reason for each entry; a structural test checks what the program uses directly
against it (the imports in `src/`, `scripts/` and `tests/`, the dependencies in `frontend/package.json`) and names the
package tool or the reason on a hit. A blocked tool that comes only as a dependency of a package tool (Uvicorn and
Starlette under the MCP SDK, `@popperjs/core` under Tabler) is no hit; the program never imports it itself.

| Reason | Tools |
| --- | --- |
| styling or components twice | Bulma, Tailwind, Pico, Element Plus, Naive UI, Vuetify, Quasar, PrimeVue, Oruga, Buefy, Headless UI, Shoelace and Web Awesome, Bootstrap's JavaScript (`data-bs-*`), `@popperjs/core`, the package `bootstrap` (Tabler ships its own), Tabler's JavaScript (`@tabler/core/dist/js`), Tabler Icons (`@tabler/icons`, `-vue`, `-webfont`), Tabler's extra stylesheets (`tabler-vendors`, `-flags`, `-payments`, `-socials`, `-themes`, `-props`, `-marketing`) and theme attributes (`data-bs-theme-primary`, `-base`, `-radius`, `-font`), Font Awesome, Bootstrap Icons |
| data, API or forms twice | axios, ky, vue-i18n, pinia-plugin-persistedstate, FormKit, vee-validate, Inertia, Django Ninja, Django REST Framework, openapi-typescript |
| interface twice | Chart.js, ApexCharts, Unovis, vue-sonner, Vue Toastification, Notivue, SweetAlert2, hotkeys.js, vue-draggable-plus, grid-layout-plus |
| jobs or schedules twice | Celery, Huey, django-q2, RQ, Dramatiq, APScheduler, schedule, django-tasks, django-tasks-db |
| server twice | Waitress, Gunicorn, Uvicorn, Flask, FastAPI |
| security or architecture | Redis and Valkey, Django Channels, Centrifugo, django-cors-headers, django-csp, django-allauth, django-two-factor-auth, Django's admin with Unfold or Jazzmin, django-lifecycle, unplugin auto-import and components, Dexie or IndexedDB for program data |
| license | Shepherd.js (AGPL-3.0) |

Everything not on the list is open to STK-06.

**Why.** A short list of real conflicts protects the package without taking away the freedom to extend it. The test
makes the list a gate instead of a hope.

**Rejected alternatives.** "Block everything not in the package": agents could no longer build what no template
foresees. "No list of blocked tools, rely on review": one overlooked dependency is enough to start a second way.

**Applies when.** Always; the test runs in every gate.
