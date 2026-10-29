# Interfaces (UI)

The interfaces every program has, the web server and its processes, the Django pages, the Vue app with Bootstrap and
BootstrapVueNext, state and forms, the build, theme, workbench, status page, accessibility, texts, notifications and
the HTTP API. The tools and their rules of use are in `stack.md` (STK-02); the CLI has its own file (`cli.md`). Load
this file whenever the web interface or the API is planned, built or changed, and for the UI language question.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## UI-01 Every program: web interface, CLI, HTTP API and MCP

**Rule.** Every Aquarium program has a web interface (Django with a Vue app), the CLI (CLI-01), the HTTP API (UI-18)
and the MCP server (MCP-01). There are no CLI-only programs; an existing CLI-only program gets a web interface when it
is converted (CNV), and the agent says so at the start. Domain and use cases are the same behind every interface.

**Why.** Users of self-hosted programs expect to open them in the browser; agents and scripts use the API and MCP.
One fixed set of interfaces means one tested way to build, run and secure every program.

**Rejected alternatives.** "A web interface only on request": two kinds of programs with two sets of rules, and most
programs grow a browser interface later anyway. "FastAPI or Flask for small programs": a second framework next to
Django (STK-07).

**Applies when.** Always.

---

## UI-02 Web server and processes

**Rule.**

- `myprog serve` is the container's main process (PID 1) and supervises two child processes: **Granian** (WSGI) with
  Django, and the **worker process** with the clock loop for schedules and the job runner. The two talk only through
  the database; no Python objects are shared.
- Granian runs **2 to 4 workers**: at every start `serve` measures the usable cores (CPU affinity and the cgroup quota,
  the smaller value) and starts `max(2, min(cores, 4))` workers; each worker grows its thread pool under load up to
  **32 threads** and shrinks it when idle. These limits are constants in the code, never settings. A project raises the
  maximum of 4 only when its load test shows the benefit, recorded as an ADR with the measurements.
- No state that must hold for all users lives in a worker's memory (ARC-01); sessions, sign-in protection, events and
  the queue are in the database, so any worker can answer any request.
- Live updates use **polling**: endpoints with `after=<id>` and ETag, `304 Not Modified` when nothing changed; the
  Vue app polls through Pinia Colada and pauses in a hidden tab. No Server-Sent Events, no WebSockets.
- Inside the container the server binds to `0.0.0.0`, so **authentication is always on**. The Compose templates
  publish the port on `127.0.0.1` unless `network_access` says otherwise; reverse proxy and HTTPS follow SEC-07.
- `/health` answers without login and reports both child processes; the container health check uses the `health`
  command (CTR-10).
- Process supervision (CTR-15), the memory emergency mode (CTR-16) and the limits of the request body (SEC-08) have
  their own rules.

**Why.** Granian runs several Django processes with dynamic threads in one small binary; the worker process keeps long
work away from the requests. Measuring at start fits the program to the machine without a setting to get wrong.
Polling with ETag costs almost nothing when idle and needs no long-lived connections, which would tie up a thread each.

**Rejected alternatives.** "Waitress": one process only, so one slow request or a crash affects everyone. "Gunicorn
or Uvicorn": a second server type for no gain. "WebSockets or Server-Sent Events": with several processes they need a
shared channel layer (Redis, STK-07), and progress every few seconds does not need them. "A SharedWorker that polls once
for all tabs": hidden tabs pause anyway, so mostly one tab asks; it needs a fallback where browsers lack it (Chrome on
Android until 2026), a second data path next to Pinia Colada and exceptions in the CSP.

**Applies when.** Always.

---

## UI-03 Django pages: sign-in and error pages only, with Bootstrap and htmx

**Rule.** Django renders only these pages, with Django's template language, the Bootstrap stylesheet (UI-06) and
**htmx on every one of them, always**:

| Page | htmx is used for |
| --- | --- |
| Setup (first account, one-time code from the container log) | checking the code without reload, password rules live, step by step |
| Sign-in (with the two-factor step when `two-factor` is kept) | errors without reload, the wait of the sign-in throttle; then on to `/app/` or `next` (an address of the program only) |
| Sign-out | `POST /logout`, started from the Vue app |
| Maintenance (503) | polling `/health`, whose answer to htmx reloads the page once the restore is over |
| Errors 400, 403, 404, 500 | "back to the app"; the error ID of a 500 with a copy button |

Everything else is the Vue app (UI-05). htmx stays on these pages even where a plain form would do, and is never
removed. htmx is vendored (version, license and checksum in `targets.toml`) and runs with `allowEval = false`. Each
form sends itself with htmx and gets back only the part that changes; an error page replaces the whole page. One base
template carries the stylesheet, htmx, `icons.svg` (Lucide icons through `{% icon "name" %}`) and the pages' own small
script from the build (`frontend/src/pages/`), which does only what htmx cannot: copying to the clipboard and counting
down a wait.

**Why.** Sign-in and error pages must work before the Vue app is loaded and when it cannot load; passwords never pass
through the app's code. One fixed technique for these pages keeps them alike in every program.

**Rejected alternatives.** "Sign-in inside the Vue app": passwords and the session cookie would depend on the
JavaScript bundle. "Django pages for the whole interface": a second interface technique next to Vue.

**Applies when.** Always.

---

## UI-04 Django specifics

**Rule.**

| Topic | Django |
| --- | --- |
| Accounts | Django's accounts with two roles: `is_staff` is the administrator; every account may run commands of the levels `read` and `operate`, administrators also `admin` (UI-18); the first account is an administrator, set first as `password_setup` decides (PLN-05); managed through catalog commands (`dir user`, `new user`, `edit password`, `del user`), in the CLI, the Vue app and the API (SEC-09) |
| ORM | only for accounts, sessions and sign-in protection, in `/data/web.sqlite` with Django migrations; the program's own tables stay in the program database with SQL migrations (DAT-04) |
| Admin | none: every administrative function is a catalog command with the administrator level, shown in the Vue app's administration area |
| Security | Django middleware and Django's content security policy, configured and tested (SEC-08) |
| Static files | WhiteNoise (UI-10) |
| Entry | `settings.py` only translates the `Settings` object; `myprog manage …` hands only the maintenance commands `migrate`, `showmigrations`, `check` and `clearsessions` to Django and refuses every other one (such as `createsuperuser` or `changepassword`) with exit code 2 and the catalog command to use; no `manage.py` |
| Pages | the pages of UI-03; `index.html` of the Vue app for every address below `/app/`; the API below `/api/` |

**Why.** Django's own mechanisms are mature and well known; using them for what they do best (accounts, sessions,
security middleware) and nothing else keeps the program's logic in its use cases.

**Rejected alternatives.** "Django's admin": it writes past the use cases (no checks, events or undo) and is a second
interface the CLI, API and MCP know nothing about. "A separate `manage.py`": a second entry point next to the CLI. "`manage` passes everything on": `createsuperuser`
and `changepassword` would manage accounts past the use cases and the audit (LOG-14).
"Own values in `settings.py`": they would bypass the value precedence (FMT-11).

**Applies when.** Always.

---

## UI-05 The program interface is one Vue app

**Rule.** The whole program interface is one Vue app under `/app/`: status, jobs, schedules, backups, settings,
administration, the user's own account, "About" and, in development mode, the workbench (UI-12). It talks to the
server only through the HTTP API (UI-18). Django serves the same `index.html` for every address below `/app/`; Vue
Router with typed routes takes over. The page carries no data: the app reads the account, the program and the mode
first (`GET /api/v1/session`) and the texts (UI-15), and shows placeholders until both are there. The session is Django's cookie (HttpOnly, SameSite=Lax); every changing call
sends the CSRF token as a header; `401` leads to the sign-in page with `next`, `412` shows "changed in the meantime,
reload", `429` shows the waiting time. While a call cannot reach the program, the app says "no connection,
reconnecting", asks `/health` until it answers and then loads its data again, without reloading the page; when the
polled session reports another program version, it offers "new version, reload" and never reloads by itself. The
icon (`config/frontend/icon.svg`), and with the block `installable-app` the manifest, its icons and the service worker
at `/app/sw.js`, are public like `/health`: they hold nothing but the program's name and look. The base and the
building blocks of the interface are in STK-02.

**Why.** One interface technique for the whole program: every screen is built the same way, with the same state
rules, the same components and the same tests.

**Rejected alternatives.** "Server-rendered pages with Vue islands where needed": two ways to build a screen, and the
line between them moves with every requirement. "A second app for administration": the same components twice.

**Applies when.** Always.

---

## UI-06 Styling: Bootstrap 5.3 through Sass

**Rule.**

- Bootstrap 5.3 as Sass sources, built by Vite into one stylesheet for the Django pages and the Vue app.
- Only the Bootstrap modules the template and the project use are imported. Dart Sass deprecation warnings are
  silenced for Bootstrap's own sources only; the project's Sass uses `@use` and builds without warnings.
- **Bootstrap's JavaScript is never used** (no `data-bs-*` attributes, no Bootstrap JS classes); behaviour comes from
  BootstrapVueNext (UI-07).
- Utility classes only for spacing, alignment and the grid. Look comes from components and tokens; class names of own
  components describe the component, not its look.
- Own styles live in Sass partials, one per component, using only tokens (UI-11); Vue components have no `<style>`
  block.
- Plain CSS for layouts that Bootstrap does not cover: container queries and CSS grid, with tokens.

**Why.** Bootstrap is the most widely known styling framework, with mature, accessible components, colour modes and a
contrast function at build. One stylesheet built from Sass keeps the look in one place for both kinds of pages.

**Rejected alternatives.** "Bulma, Tailwind or Pico": second styling systems (STK-07). "Bootstrap's own JavaScript":
it changes the DOM behind Vue's back. "Utility classes for everything": the look would spread over the markup instead
of living in components and tokens.

**Applies when.** Always.

---

## UI-07 Components: BootstrapVueNext

**Rule.** Every interactive element (modal, dropdown, tooltip, popover, toast, offcanvas, tabs, form fields) comes from
BootstrapVueNext. Own components exist only where BootstrapVueNext has none, built on its parts and Bootstrap's
classes. Two functions are used for feedback: `notify()` shows a toast with an `aria-live` region; `confirm()` shows a
dialog that, for a changing or deleting command, first shows the result of the dry run (UI-18) and then asks. No other
toast, dialog or component library is used.

**Why.** BootstrapVueNext implements Bootstrap's components as real Vue components, with focus handling, positioning
and ARIA done once and tested by many projects. The dry run in `confirm()` shows the user what will happen before it
happens.

**Rejected alternatives.** "Own components for everything": much code for what a maintained library already does
well. "Bootstrap's own JavaScript next to Vue": two owners of the same DOM.

**Applies when.** Always.

---

## UI-08 State, data and forms

**Rule.**

- **Server state** comes only from Pinia Colada queries and mutations over the generated client (UI-18): caching,
  merging identical requests, refreshing after a change, and polling (UI-02). No hand-written `fetch`.
- **Interface state** (open panels, selections) lives in Pinia stores; **device comfort** (a folded sidebar) in
  `useStorage`; **user preferences** that should follow the user (theme, language, table columns, dashboard layout)
  are stored on the server through the API: fields of the account, changed with `edit preference`.
- **Forms** use the own composable `useForm` on BootstrapVueNext fields: values, validation with the Zod schemas the
  generator writes from the catalog, field errors, and server errors mapped from `ErrorReport` to their fields. The
  server stays authoritative.
- Changing calls send `If-Match` with the version of the record; on `412` the form keeps the user's input and offers
  to reload.

**Why.** Every kind of state has one place, so no screen keeps its own copy of server data that drifts. Schemas
generated from the catalog mean the browser checks exactly what the server checks.

**Rejected alternatives.** "Pinia for everything": server data would be cached by hand in every store. "vee-validate
or FormKit": they duplicate `useForm` and lag behind the Zod version (STK-07). "Hand-written validation rules in the
browser": a second source next to the catalog.

**Applies when.** Always.

---

## UI-09 How Vue is written

**Rule.**

- Vue 3 with Vite and TypeScript, single-file components, Composition API with `<script setup lang="ts">` only.
- Precompiled templates: no `unsafe-eval`, the CSP stays `'self'`.
- Vue Router with typed routes; route names are checked by `vue-tsc`.
- VueUse `core` for browser behaviour (keyboard, clipboard, visibility, media queries, title); `integrations` only for
  `useSortable` and what BootstrapVueNext needs. `useFetch`, `useAxios` and `useEventSource` are never used.
- The rules of STK-04 apply: native first, the DOM belongs to Vue, fixed places for state, reduced motion.
- Checks: ESLint with `eslint-plugin-vue` and `typescript-eslint`, and `vue-tsc`; Biome for JS, CSS and JSON and for
  formatting TypeScript.
- Tests: Vitest for components and composables, with the API mocked only through MSW handlers typed from the
  generated types; Playwright for the interface.
- Imports are written out; no automatic imports.

**Why.** One way to write components keeps screens written by different sessions alike. Explicit imports keep the code
searchable and reviewable.

**Rejected alternatives.** "Options API or mixed styles": two patterns for the same thing (ARC-08). "Runtime template
compilation": needs `unsafe-eval` in the CSP. "Automatic imports": hidden dependencies and generated declaration files.

**Applies when.** Always.

---

## UI-10 Frontend build and supply chain

**Rule.** Node.js (build and development only, never in the final image) and all npm packages are part of the
toolchain release. They are installed offline from the lock file with integrity checksums (`npm ci --offline`), without
running package scripts. The build is its own Dockerfile stage; only the built static files go into the final image.

- Built files have a content hash in their names and are listed in Vite's manifest; Django reads the manifest for
  the app's page, the stylesheet and `icons.svg`. WhiteNoise serves hashed files with
  `Cache-Control: max-age=315360000, public, immutable`; the browser's cache never keeps the app's page (`no-store`,
  SEC-08), only the service worker of the block `installable-app` keeps it as the app's shell (UI-05).
- No `data:` address in a built stylesheet: the build writes every image of one into a file of its own (SEC-08).
- In development, `scripts/vue.py dev` starts Vite's dev server with hot reload and a proxy to Django, so cookie, CSRF
  and paths work as in production on one origin; ports only on `127.0.0.1`. The CSP is loosened for the dev server
  only in development mode. To see the result exactly as in the image, `scripts/vue.py build`.
- The license audit covers every npm package, including transitive ones, and lists them in
  `THIRD_PARTY_NOTICES.md`; NOTICE files of Apache-2.0 packages go into the image's license collection (LIC-05).

**Why.** The npm ecosystem is the largest supply-chain risk in web development. Offline installs from verified
archives make the build reproducible; hashed names let browsers cache for good and still get every update.

**Rejected alternatives.** "`npm install` in the build": the result depends on the registry on build day. "Fixed file
names": browsers either check again and again or keep old files after an update. "A rebuild on every change instead of
the dev server": slow, and a second way to develop the interface.

**Applies when.** Always.

---

## UI-11 Theme from `ui.json`

**Rule.** Colours, fonts, spacing, radius, shadow, durations and blur live only in `config/frontend/ui.json`. The build
translates them into Bootstrap's Sass variables before Bootstrap is compiled; Bootstrap derives hover, subtle and
emphasis shades and picks text colours with its contrast function. The dark scheme is part of `ui.json` and becomes
Bootstrap's dark colour mode, which follows the account's theme (`data-bs-theme` on `<html>`, set by the pages and the
app) and, without a choice, the device's setting. The program's icon is `config/frontend/icon.svg`, from the same
design. At start the program still checks `ui.json` (names, values, the contrast of the base pairs) and refuses to
start on an invalid file.

**Why.** One source for the look (PRI-13). Bootstrap needs the colours at build to derive its shades; the start check
catches a broken file before a user sees it.

**Rejected alternatives.** "Hand-written theme CSS": the tokens would have a second source. "Colours only at runtime
through CSS variables": Bootstrap's derived shades would not follow them.

**Applies when.** Always.

---

## UI-12 Design tokens and the workbench

**Rule.** The design phase (PLN-16) ends with the chosen direction written as design tokens into `ui.json`. The
workbench `/app/styleguide` (development mode only) shows every token in light and dark, the contrast pairs, and one
section for every tool of the package (STK-03) with a live example and its rule of use. Playwright checks every
section: no CSP violation, keyboard operation, labels and names, contrast; screenshots of the workbench are part of the
interface tests. When a building block is pruned, its section goes with it.

**Why.** The workbench makes the design and every shipped tool visible and testable in one place; agents and users
check new components against it.

**Rejected alternatives.** "Design documentation as images": it drifts from the real components. "Test the tools only
where the template's pages use them": tools used only by projects would be untested.

**Applies when.** Always.

---

## UI-13 Status page in every program

**Rule.** The Vue app has a status page behind the login, showing:

- running jobs with progress, and the queue,
- recent events and errors with their error IDs, from the event table (polling, UI-02),
- system status: measured cores and quota, Granian workers and threads, the stage of the memory emergency mode,
- the last backup and where it went (BAK),
- a chart of recent activity when `charts` is kept.

The container logs go to stdout and stderr, so that the log views of Unraid, TrueNAS and Portainer show them (LOG-08).

**Why.** Users of NAS containers rarely open a terminal. The status page answers "is it working, and what went wrong?"
where they already are.

**Rejected alternatives.** "Show the log files in the browser": raw logs are hard to read; the event table shows what
matters, with error IDs that point into the logs.

**Applies when.** Always.

---

## UI-14 Accessibility: baseline always, WCAG 2.2 AA on request

**Rule.** The baseline always applies: semantic HTML, full keyboard operation, labelled input fields, visible focus,
sufficient contrast, no information conveyed by colour alone, motion only without `prefers-reduced-motion`; decorative
icons carry `aria-hidden`, a button with only an icon carries `aria-label`; charts have `aria` and `decal` on and show
their data as a table as well. Contrast
is measured, not assumed: Playwright reads the colours actually drawn in the workbench, in light and dark, including
focus and disabled states, and checks the WCAG ratio with its own calculation. WCAG 2.2 level AA, including a screen
reader check, is decided by the user in planning (`accessibility`). Playwright tests cover keyboard paths, focus and
labels.

**Why.** The baseline costs little when built in from the start. Measuring the drawn colours checks what the user
really sees, however Bootstrap derives its shades.

**Rejected alternatives.** "Accessibility later": retrofitting it means reworking every component. "Check only the
token pairs": derived shades and glass surfaces would go unchecked. "AA for everyone": a significant effort that not
every private tool needs.

**Applies when.** Always.

---

## UI-15 All user-visible text from i18n JSON; UI languages are mandatory

**Rule.** Every text a user sees (CLI messages, Django pages, the Vue app, notifications, error messages) comes from
the i18n JSON files in `config/frontend/i18n/`. The Vue app loads them once at start through `GET /api/v1/texts` and
uses its own small `t()` with the same placeholder syntax (`{name}`); numbers, dates and plurals are formatted with the
browser's `Intl` (a text with plural forms has one key per category of `Intl.PluralRules`, `<key>.one`,
`<key>.other`, chosen by `count`). The texts under `offline` go into the build instead, in every UI language: the app
says with them that the program cannot be reached, when the API cannot deliver texts either; it takes the language of
the texts it loaded last. A structural test checks that every key used in `frontend/src` exists in every UI language.
The only exception are Swagger UI's own labels on the API page (UI-18). The UI
languages (`ui_languages`) are a mandatory item that only the user answers (PLN-05): English always, German as a
second language if the user wants it; without German the setup step removes `config/frontend/i18n/de.json` and the
tests that switch to German (SET-11). Command
descriptions in `--help --json` are always in English plus the UI languages (CLI-06). Django's built-in translations
stay gettext (FMT-13). A new `ui.language` applies at once in every process, wherever it was set: each one reads the
settings file again when it changed (ARC-01).

**Why.** Texts in code cannot be translated or corrected without a code change, and they drift between interfaces. One
source for every interface keeps the wording identical.

**Rejected alternatives.** "vue-i18n": a second translation system next to the JSON files (STK-07). "gettext for
everything": a second format next to JSON. "English by default": the program may be meant for people who do not read
English.

**Applies when.** Always.

---

## UI-16 Notifications: optional block, service provided by the user

**Rule.** If the user wants notifications (`notifications`, PLN-05), the `notifications` block sends them through
Apprise (e-mail, ntfy, Gotify, Telegram and many others). Which events notify (for example job finished, job failed,
backup failed, a stage of the memory emergency mode) is set in YAML. The service and its access are provided by the
user; the Apprise URLs contain credentials and are therefore read from a Docker secret (SEC-05). The agent asks for the
service as an open question and helps set it up. In-app feedback is separate: `notify()` (UI-07).

**Why.** Programs that run unattended need a way to report problems. Apprise covers almost every service through one
interface, so the program does not need a client per service.

**Rejected alternatives.** "One fixed channel (e-mail)": users already have their preferred channel. "Notification
URLs in YAML": they contain tokens and passwords.

**Applies when.** The `notifications` block is kept.

---

## UI-17 `/llms.txt` for every program

**Rule.** Every program serves `/llms.txt`: a short plain-text description for AI agents with the program's purpose,
the documentation links and the discovery chain (CLI-11), including the OpenAPI document. It is generated from
`pyproject.toml` and the catalog, served without login, and contains nothing the README does not publish.

**Why.** Agents that meet the program through its web address find their way to the commands, the API and the MCP
server without guessing.

**Rejected alternatives.** "Rely on the README": an agent that only knows the URL does not see the repository.

**Applies when.** Always.

---

## UI-18 HTTP API generated from the catalog

**Rule.** Every catalog command except `serve`, `shell` and `manage` is an HTTP endpoint below `/api/v1/`, named by
its verb and object (`GET /api/v1/dir/file`, `POST /api/v1/set`), behind the login of the web interface:

| Catalog | API |
| --- | --- |
| reading command | `GET`, arguments in the query |
| verb `del` | `DELETE`, arguments in the query |
| every other command that changes data, also one that deletes or overwrites on the way (`backup`, `restore`), and every long-running command, also a reading one (`verify`): it creates a job | `POST`, arguments as one JSON object |
| `reads_without` (`set` without `value`) | additionally `GET` for the reading form |
| `Level` | `read` and `operate`: every signed-in account; `admin`: administrators |
| exit code | HTTP status: 2 → 400, 3 → 500 (400 when the call's input is at fault), 4 → 502, 5 → 422, 6, 7 and 130 → 409, 1 → 500; a missing object → 404, not allowed → 403, an old version → 412 |
| confirmation (CLI-07) | `dry_run` returns the preview, `confirm: true` carries it out; without either, 400 |
| `reauthenticate` | a fresh confirmation of the own password (`POST /api/v1/confirmation`), else 403 (SEC-09) |
| secret argument | only in the body of a `POST`, `writeOnly` and `format: password` in OpenAPI, never in a response, masked in the log |

Arguments carry the use case's parameter names (`dry_run`). Every error is an `ErrorReport` as `--json` writes it
(CLI-06), with the error ID of the log and the `argument` it is about, so that a form marks its field; below `/api/`
also a missing login (401), an unknown address (404) and an unexpected error (500) answer that way, never with a
page or a redirect.

Lists are paged with a cursor (`after`, `limit` with a default of 100 and a maximum of 1000, `next` in the result;
CLI-06). A record that several people may change carries a **version** stored with it; the result names it, the
answer sends it as `ETag`, a change needs it as `If-Match` (428 without, 412 when the record moved on), and the
adapter compares and writes in one step. Reading answers carry an `ETag` and answer `304` to `If-None-Match`.
Expensive commands have a per-account limit (`calls_per_minute` in the catalog, counted in the program database,
`429` with `Retry-After`). Long-running commands are jobs (DAT-10): the API answers `202` with the job and its address
(`Location: /api/v1/jobs/<id>`), which tells the job's state and, once it ended, the command's result or error; a dry
run answers at once. Endpoints that are no command (the confirmation,
polling for events, the texts, the session the Vue app reads first, the OpenAPI document) get an additional schema in
the same generator; a structural test checks that no JSON endpoint is without a schema.

The own generator writes from the catalog: the OpenAPI document (`/api/openapi.json` behind the login, and
`docs/openapi.json` with a drift test), with `x-aquarium` for what the catalog knows beyond OpenAPI (level,
confirmation, version, pages), the TypeScript types, the client, the Zod schemas, the query keys of Pinia Colada,
and per command what the interface must know before calling it (confirmation, password, version, job), which
`confirm()` (UI-07) reads.
`docs/api.md` describes the API in both languages.

**API reference (block `api-docs`).** The administration area of the Vue app has a page "API" that embeds Swagger UI
in one wrapper component, reading `/api/openapi.json`; there is no other Swagger route. In operation it is read-only
("Try it out" off), in development mode "Try it out" is on. This is the only place where three exceptions apply, and
only here: Swagger UI brings React and manages its own DOM (STK-04); its own labels stay English, with a short note in
the UI languages from i18n at the top ("the API is code, its reference is in English"); its look is brought as close
to Bootstrap as possible by an own stylesheet that maps Swagger UI's classes to the tokens of `ui.json`, in light and
dark. Everything else applies in full: administrators only, CSP without loosening, a workbench section, keyboard
operation, and the contrast measurement, whose findings are fixed in that stylesheet.

**Why.** One catalog entry gives the CLI, the API, MCP, the documentation and the browser's types and checks. Nothing
is described twice, so nothing can drift.

**Rejected alternatives.** "Django REST Framework or Django Ninja": a second description of every command next to the
catalog (STK-07). "`DELETE` for every command that deletes data": `DELETE /api/v1/backup` would surprise every
client and proxy, which read `DELETE` as "remove this address". "A checksum of the record as its version": there is
a moment between comparing and writing. "openapi-typescript or another generator for the browser types": a heavy
tree of dependencies for what the catalog generator already knows. "Hand-written endpoints": they drift from the
CLI. "Swagger UI on a route of its own": a second interface outside the Vue app.

**Applies when.** Always.
