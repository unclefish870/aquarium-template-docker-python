# The deviation report, the old parts in Aquarium, and the plan

How the inventory becomes `records/conversion/deviation-report.md` (CNV-03), where each part of an old program goes in
Aquarium, what happens to old tools and CI (CNV-09), and how the conversion is cut into milestones (CNV-04). The rules
are in [rules-conversion.md](rules-conversion.md).

## 1. Writing the report

Work from the inventory, section by section of the template `conversion-deviation-report.md`:

1. **Commitment:** the rebuild spectrum from the inventory; the sentence that every rule applies in full stays as it
   is.
2. **Rule areas:** one row each. "Complies" only when the old part already meets every rule of the area and stays
   unchanged; a part that needs any change "deviates". The Aquarium means are named concretely (`outgoing`, a
   `schedulable` command, `settings.xml`), the effort as small (within one step), medium (one milestone) or large
   (several milestones), the rule IDs those of the area.
3. **Functions:** one row per function of the inventory, also behavior found only in the code. Target: the module,
   the command (`verb object`), the view. Decision: keep or drop, the user's. A behavior that looks like a bug (a
   wrong rounding, a silent data loss) gets its own row with the question "keep as it is, or fix?"; the answer becomes
   a plan item, never an assumption.
4. **Pitfalls:** each hit of the inventory with its fix and how it is proven fixed (a gate, a test).
5. **Overlapping files** (way A): from the output of `prepare`; filled in the setup step.
6. **Look:** each screen and element whose look cannot stay, the nearest allowed solution, the rule that forces it.
7. **Rule deviations** the user asks for: only real ones (PRI-05, PRI-06), never a package tool (STK-05).
8. **Approval:** filled only when the user approves.

**Presenting it.** The user gets a short summary in the working language, not the whole file: what stays, what is
rebuilt, the effort in milestones, and the decisions that are theirs: every dropped function, every visible change,
every question about a likely bug, every license question. Approval is explicit ("yes, approved"); then the `Status`
line becomes `Status: approved on YYYY-MM-DD by <name>`. A later change of the report is approved again.

## 2. Where the old parts go

What the old program does stays; how it does it becomes Aquarium's way. The area skill knows the details.

| The old program has | In Aquarium | Skill |
| --- | --- | --- |
| routes or controllers with business logic (Flask, FastAPI, Express, Django views, PHP pages) | a use case per function and its catalog command; the HTTP API `/api/v1/` follows from the catalog | `aquarium-backend` |
| a CLI (argparse, click, Typer, shell scripts) | catalog commands with the fixed verbs; `myprog <verb> <object>` | `aquarium-backend` |
| background work (Celery, RQ, threads, `asyncio` tasks) | a job on the one queue, or a task with items | `aquarium-backend` |
| timed work (cron on the host, APScheduler, Celery beat, a loop with `sleep`) | a `schedulable` command; the user makes the schedule | `aquarium-backend` |
| calls to other services (requests, httpx, SDKs over HTTP) | `outgoing` with a connection set up in the app | `aquarium-backend` |
| e-mail, chat or push notifications | Apprise in `platform/notify.py`, the service the user's | `aquarium-backend` |
| calls of other programs (`subprocess`, shell-outs) | the tool runner `platform/tools.py`, one wrapper per tool | `aquarium-backend` |
| uploads and downloads | the module `transfer` with `UploadZone`, `DownloadButton`, `ExportButton` | `aquarium-backend` |
| `.env`, `os.environ`, config constants, a settings library | settings in `config/settings/settings.xml`, developer values in `config/backend/app_config.yaml`, secrets as Docker secrets | `aquarium-backend`, `aquarium-security` |
| its own users, passwords, JWT, an auth service | Django's accounts, roles and sessions; two-factor as a block | `aquarium-security` |
| tokens for other programs, a public API | the block `external-access`; old URLs become `/api/v1/…`, a visible change for API users | `aquarium-external-access` |
| its own database (PostgreSQL, MySQL, MongoDB, SQLite) for the program's information | tables in `program.sqlite`, documents, or reference data; the data migrates (CNV-10) | `aquarium-data` |
| a database the user keeps for other programs too | working data outside through the block `external-db` (PostgreSQL, MariaDB, MySQL, a SQLite file); another system migrates | `aquarium-data` |
| JSON or pickle files, shelve, files written next to the code | tables or documents for program data; files on `/data` through the file gateway | `aquarium-data` |
| Redis or memcached as a cache | Halo through Django's cache framework | `aquarium-data` |
| `print`, ad-hoc logging, log files | `logging` with the module's events in logfmt; the event table | `aquarium-operations` |
| several containers (web, worker, cache, database) | one container; `serve` supervises web server and worker | `aquarium-container` |
| React, Angular, Svelte, jQuery, server-rendered pages | the Vue 3 app; server pages only for errors and maintenance | `aquarium-frontend` |
| `fetch`, axios, React Query, Redux, Zustand, Vuex | Pinia Colada over the generated client; Pinia only for interface state | `aquarium-frontend` |
| WebSockets, Server-Sent Events | polling with `after` and ETag | `aquarium-frontend` |
| i18next, vue-i18n, texts in the code | i18n JSON and `t()` | `aquarium-frontend` |
| Tailwind, MUI, Bootstrap's JavaScript, custom CSS, an icon font | Tabler's Sass with tokens from `ui.json`, BootstrapVueNext, the template's components, Lucide | `aquarium-ui` |
| Chart.js, Recharts, D3 charts | Apache ECharts | `aquarium-ui` |
| pip, Poetry, Pipenv, yarn, pnpm, bun | uv and npm with their lock files | `aquarium-stack` |

Before a function is rebuilt, the agent checks whether Aquarium already does it: accounts, roles, settings, jobs,
schedules, backup, `transfer`, `outgoing`, audit, logging, CLI, API, MCP and the interface frame are never written a
second time (STK-01, STK-05). Only what remains is a new module (ARC-02 to ARC-05, ARC-13) or, beyond the package,
an extension by STK-06 with an ADR.

## 3. Old tools and CI (CNV-09)

| The old tool | What happens |
| --- | --- |
| flake8, pylint, black, isort, autopep8 | ruff and mypy replace them (`aquarium-code-quality`) |
| ESLint and Prettier configurations, stylelint rules of its own | Aquarium's Biome, ESLint and stylelint configuration |
| webpack, Parcel, Create React App, Gulp | Vite in `frontend/` |
| unittest, nose, Jest, Cypress, Selenium | pytest, Vitest, Playwright; the old tests run until their cases are covered (§5) |
| Makefile, task runners, shell scripts for the build | `scripts/`, `scripts/dev` and `scripts/gates` |
| the old CI (GitHub Actions, GitLab CI, Jenkins) | Aquarium's CI (REL-06); a job without counterpart (an upload to a service the user needs) only by STK-06 |
| a tool without overlap that a kept function needs | kept or added by STK-06: purpose, license, ADR, in the plan |

Old configuration values (in `.ini`, `.env`, YAML, JSON) move into Aquarium's formats (FMT); a value the users of the
old program set becomes a setting, carried over by the migration (CNV-10).

## 4. The plan of a conversion (CNV-04)

The planning of a new program with these additions:

- The discovery is the inventory; the requirements contain every function the report keeps, each with its acceptance
  criteria, written from the user's view, not copied from the old code.
- `conversion_path` and `migration` are among the mandatory items; `migration` is answered by the approved report
  and the migration path.
- The milestones, in this order: the setup step (CNV-06); then the modules, in the order in which the modules depend on
  each other's data, each one rebuilding its functions with their characterization tests green; the data migration once
  the modules that own the data exist (CNV-10); the closing milestone (FIN-01).
- **Scope "single modules"** (PLN-19): each converted module takes over its functions and their data completely; the
  old program stops offering them when the user switches; a piece of data is written by only one of the two programs
  at a time.
- **Extending:** the conversion milestones first, the extension in its own milestone after them.

## 5. Old tests

The old tests stay runnable in the dev container (or in their throwaway container for another language) while they
still prove something the new tests do not. A module's milestone converts or removes the old tests of that module once
its characterization and unit tests cover their cases; the commit names which old tests it retires and why. No old
test is deleted while it is the only proof of a behavior.
