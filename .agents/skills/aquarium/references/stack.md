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
removed when the program does not use it; BLK-02, STK-03). Every tool also has a section in the workbench (UI-12) and
tests.

**Operation and backend**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Program type | web interface, CLI, HTTP API and MCP (UI-01) | always; there are no CLI-only programs | base |
| Base image and runtime | `debian:13-slim` by digest, Python from python-build-standalone (CTR-02, CTR-03) | missing system parts as `.deb` from the toolchain | base |
| Processes | one container; `serve` is PID 1 and supervises the web server and the worker process (UI-02) | the processes talk only through the database | base |
| HTTP server | Granian (WSGI) (UI-02) | 2–4 workers by measured cores, up to 32 threads each | base |
| Web framework | Django (UI-04) | its ORM only for accounts, sessions and sign-in protection | base |
| Static files | WhiteNoise | hashed names `immutable`, `index.html` `no-cache` (UI-10) | base |
| Commands | the command catalog (CLI-02) | single source for CLI, API, MCP, schedules and the command palette | base |
| HTTP API | generated from the catalog, `/api/v1/`, OpenAPI (UI-18) | long-running commands are jobs | base |
| Generated code | own generator from the catalog: OpenAPI, TypeScript types, client, Zod schemas, query keys (UI-18) | not for hand-written endpoints without schema | base |
| Live updates | polling with `after` and ETag/304 through Pinia Colada (UI-02, UI-08) | no Server-Sent Events, no WebSockets | base |
| AI agents | MCP from the catalog (MCP-01) | never password or two-factor commands | base |
| Background work | own job system, queue in SQLite, every job a child process (DAT-10); Django Tasks (`@task`) as the API in program code | fair slots by the container's offer, retries, time limit; no setting for how many | base |
| Items of a job at a time | `adaptive-concurrency`'s `Controller` behind `platform/parallel.py` (DAT-11) | only the decision; pool, order and progress stay the program's | building block `parallel` |
| Schedules | own clock loop in the worker process, `croniter` only in `platform/cron.py` | cron string plus short forms | base |
| Internal data | SQLite (`program.sqlite`, `web.sqlite`) | the program's own information first in the database | base |
| Document-like program information | TinyDB (DAT-07) | one writing path under a file lock | building block `tinydb` |
| Reference data | reference database from CSV seeds (DAT-09) | – | building block `reference-db` |
| Configuration | files in JSON, YAML and XML, TOML for the build (FMT) | values may be loaded into the database at start | base |
| Passwords | Django (scrypt), catalog commands with secret arguments (SEC-09) | never through MCP, only in a `POST` body | base |
| Two-factor sign-in | TOTP of its own, QR code with `segno` (SEC-09) | the user decides in planning | building block `two-factor` |
| Backup | `backup`, schedule as a preset entry (BAK) | internal data; working data only on request | base |
| Measuring | `/metrics`, load test in the full gate | – | base |
| Tests | pytest, Hypothesis, Vitest with MSW, Playwright, mutmut (QUA-09) | – | base |

**Interface**

| Purpose | Tool | Rule of use / not for | Kind |
| --- | --- | --- | --- |
| Server pages | Django templates with Bootstrap and **htmx, always** (UI-03) | only setup, sign-in (with the two-factor step), sign-out and the error pages 403, 404, 500, 503 | base |
| Program interface | Vue 3, TypeScript, Vue Router with typed routes, Pinia (UI-05) | Pinia only for interface state | base |
| Build | Vite (UI-10) | hashed names and manifest; `dev` with hot reload in development | base |
| Styling | Bootstrap 5.3 through Sass, tokens from `ui.json` at build (UI-06, UI-11) | never Bootstrap's JavaScript; utilities only for spacing, alignment and grid | base |
| Components | BootstrapVueNext (UI-07) | own components only where it has none | base |
| Server state | Pinia Colada over the generated client (UI-08) | no hand-written `fetch`, no axios | base |
| Forms | own `useForm` with Zod 4, schemas generated from the catalog (UI-08) | the server stays authoritative | base |
| Data tables | TanStack Table | every interactive table; plain display stays `<table>` | base |
| Long lists | TanStack Virtual | from about 200 rows, and log views | base |
| Search in the browser | Fuse.js | only small lists already loaded (command palette, navigation, settings); data search on the server | base |
| Behaviour | VueUse 14.2 `core`; `integrations` only for `useSortable` and what BootstrapVueNext needs (UI-09) | `useFetch`, `useAxios`, `useEventSource` never; `useStorage` only for device comfort | base |
| Motion | AutoAnimate for lists, Vue `<Transition>` for single elements | off with `prefers-reduced-motion` | base |
| Icons | `@lucide/vue`; `icons.svg` and `{% icon %}` on Django pages | the only icon set | base |
| Texts | i18n JSON, `GET /api/v1/texts`, own `t()` with `Intl` (UI-15) | no second translation system | base |
| Feedback and confirmation | `notify()` on BootstrapVueNext toasts, `confirm()` with the dry-run preview (UI-07) | no toast or dialog library | base |
| Keyboard navigation | command palette (Ctrl+K) from the views of the router, the catalog's commands they offer and the frame's actions, filtered by permission; shortcuts registered in one place, help with `?` | a command with arguments opens its view, the palette never runs it | base |
| Theme | light, dark or system per account, stored on the server (`edit preference`), `data-bs-theme` on `<html>` | without a choice the device's setting | base |
| Connection and new versions | the notice "no connection, reconnecting" while `/health` does not answer, and "new version, reload" when the session reports another version | never an automatic reload | base |
| Loading state | skeletons (Bootstrap placeholders) | no spinners for page content | base |
| Avatars | initials from the tokens | – | base |
| Installable app | web app manifest with icons and shortcuts; service worker from vite-plugin-pwa (Workbox) | only the app's shell, never API, sign-in or error pages; a new version on the user's reload; no Web Push; no second service worker | building block `installable-app` |
| Date, time, colour, range input | native `<input>` elements | no picker library | base |
| Contrast | measured in the browser over the workbench; start check of `ui.json` (UI-14) | – | base |
| Workbench | the style guide `/app/styleguide`, development mode only (UI-12) | – | base |
| Charts | Apache ECharts with vue-echarts | every chart | building block `charts` |
| Sorting by drag and drop | `useSortable` with sortablejs | always with a keyboard alternative | building block `sortable` |
| Arrangeable dashboard | GridStack inside one wrapper component | layout per user on the server | building block `dashboard` |
| Resizable panes | splitpanes | list and detail, log and controls | building block `panes` |
| Log and output view | ansi_up inside TanStack Virtual | display only, never an interactive shell | building block `logview` |
| API reference | Swagger UI inside one wrapper component on the administration page "API" (UI-18) | administrators only; read-only in operation, "Try it out" in development mode; the only place Swagger UI appears | building block `api-docs` |
| Guided tour | driver.js | the tour after setup | building block `tour` |
| Moment of success | canvas-confetti | only at the end of long actions the user started; off with reduced motion | building block `confetti` |
| Sounds and speech | native Web Audio and Speech, one composable | opt-in per user, off by default | building block `feedback` |

The exact versions are in `targets.toml` and the lock files; the package changes only with a standards release.

**Why.** One table answers "which tool, and when" for every purpose without searching, and the "not for" column ends
the overlaps before they start. Base and building block tell the agent what is always there and what may be pruned.

**Rejected alternatives.** "A list of tools without rules": the overlap between tools (Fuse.js and server search,
TanStack Table and a plain table) would be decided anew in every session. "Everything as base": every program would
carry charts, drag and drop and a dashboard it never uses.

**Applies when.** Always; before any tool is chosen.

---

## STK-03 Base and building blocks; the workbench proves every tool

**Rule.** Every tool of the package is shipped, has a section in the workbench (UI-12) showing it with its rule of use,
and is tested there (CSP, keyboard, labels, contrast in light and dark). The template's own pages use the base and,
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
4. The tool enters the toolchain like any other (PRI-15, REL-02) and follows STK-04.
5. Tool and rule of use go into the project's purpose table in `docs/architecture.md`, so the next agent uses it the
   same way.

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
Starlette under the MCP SDK) is no hit; the program never uses it itself.

| Reason | Tools |
| --- | --- |
| styling or components twice | Bulma, Tailwind, Pico, Element Plus, Naive UI, Vuetify, Quasar, PrimeVue, Oruga, Buefy, Headless UI, Shoelace and Web Awesome, Bootstrap's JavaScript (`data-bs-*`), `@popperjs/core`, Font Awesome, Bootstrap Icons |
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
