# Interfaces (UI)

Which interfaces a program gets, how Flask and Django are used, the frontend levels with their criteria, theme, status
page, accessibility, texts and notifications. The CLI has its own file (`cli.md`). Load this file when the program has
a web interface, and for the UI language question.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## UI-01 Selection rule: CLI always; Flask or Django by D1–D4

**Rule.** A fixed rule chooses the interfaces from the requirements, never the agent's taste:

1. Every program has the CLI (CLI-01).
2. If a browser interface is required: **Django** if at least one criterion applies, otherwise **Flask**:
   - D1: more than one user account (login, separate identities),
   - D2: roles or permissions,
   - D3: data stored per account on the server,
   - D4: maintaining relational data through the interface (create, edit, search in at least two entity types).
3. If a criterion is unclear, the agent asks.

Network access for a single person is not a Django criterion; Flask covers it with one password. Switching later
changes only the web entry point and the persistence adapters, recorded as an ADR. Domain and use cases are the same
in every interface.

**Why.** Flask is small and enough for a single-user interface; Django brings accounts, roles, admin and ORM
migrations, which are expensive to rebuild on Flask. Fixed criteria make the choice reproducible.

**Rejected alternatives.** "Always Django": heavy for a single-user tool. "Always Flask": multi-user programs would
rebuild what Django provides. "FastAPI": async brings nothing for CPU-bound batch tools, and it would add a second
server type (ASGI) next to Waitress.

**Applies when.** Planning (`ui_type`).

---

## UI-02 Common web rules

**Rule.** For Flask and Django alike:

- **Server: Waitress**, started with `myprog serve`. More load is handled by more container instances.
- Long jobs run in a background worker; their status lives in the database; the page shows progress with htmx polling.
- Texts come from i18n JSON through a template tag (UI-15).
- Inside the container the server binds to `0.0.0.0`, so **authentication is always on**. The Compose templates
  publish the port on `127.0.0.1` unless `network_access` says otherwise; reverse proxy and HTTPS follow SEC-07.
- `/health` answers without login for proxies and load balancers; the container health check uses the `health` command
  (CTR-10).
- Tests: test client, security headers, debug mode off, smoke test on `/health`.

**Why.** Waitress is pure Python, production-ready on its own and has no native dependencies; one server type means
one tested code path. Polling with htmx needs no WebSockets, which Waitress does not provide.

**Rejected alternatives.** "gunicorn": works well in containers, but a second server type would mean two tested code
paths for no gain at this scale. "uvicorn with an ASGI framework": see UI-01. "WebSockets for progress": not supported
by Waitress and not needed for progress updates every second or two.

**Applies when.** A web block is kept.

---

## UI-03 Flask specifics

**Rule.**

| Topic | Flask |
| --- | --- |
| Authentication | one password; its scrypt hash (Werkzeug `generate_password_hash`) on `/data` |
| Security | the project's own, tested module `security.py` (SEC-08) |
| User database | SQL migrations (DAT-04) |
| Reference database | read-only, built from the seeds (DAT-09) |
| Static files | served by Flask |
| Entry | app factory `create_app()`, called from `bootstrap.py` |
| Pages | settings, status (UI-13), backup (BAK, admin only) |

**Why.** These are the smallest complete answers for a single-user interface, each tested in the template.

**Rejected alternatives.** "Flask extensions for login, CSRF and headers": several dependencies for what one short,
tested module does.

**Applies when.** The `web-flask` block is kept.

---

## UI-04 Django specifics

**Rule.**

| Topic | Django |
| --- | --- |
| Authentication | accounts with roles |
| Security | Django middleware, configured and tested (SEC-08) |
| User database | Django migrations; the models are the schema source |
| Reference database | identical content, through a database router, models with `managed = False` |
| Static files | WhiteNoise |
| Entry | `settings.py` only translates the `Settings` object; administration through `myprog manage …`, no `manage.py` |
| Pages | settings, status (UI-13), backup (BAK, admin only), admin |

**Why.** Django's own mechanisms are mature and well known; using them as intended keeps the program maintainable by
anyone who knows Django.

**Rejected alternatives.** "A separate `manage.py`": a second entry point next to the CLI. "Own values in
`settings.py`": they would bypass the value precedence (FMT-11).

**Applies when.** The `web-django` block is kept.

---

## UI-05 Frontend levels: order and evidence

**Rule.** The frontend has two independent axes, each with levels:

| Axis | Level 1 (default) | Level 2 | Level 3 |
| --- | --- | --- | --- |
| Styling | modern CSS with tokens from `ui.json` | Tailwind | – |
| Interaction | server-side HTML, htmx, vanilla JS, Web Components | Vue islands | Vue app |

- Every requirement is planned on level 1 first (solution ladder, PRI-04).
- A higher level needs: the criterion that applies (T1–T4, V1–V6), the affected acceptance criterion ID, why the lower
  level is not enough (with the estimated code size of both ways) and the consequences (size, build, maintenance,
  licenses), recorded as an ADR.
- The levels are derived provisionally in the plan from the estimated screens and interactions, and confirmed at the
  end of the design phase step (PLN-16); a change at that point is a plan change the user approves. Later in the build
  they change only through the measurement criteria (T3, the V measurement limit), as an ADR with its own conversion
  step.
- A project never has two ways for the same thing: either CSS or Tailwind for the whole project; Vue islands follow
  the same pattern everywhere.
- The user's explicit wish is always a valid reason (T4, V6): the agent names the default and the consequences once,
  then follows the wish.

**Why.** Every level adds a build, a toolchain and a second way of thinking about the interface. Climbing only when a
fixed criterion is met keeps simple interfaces simple and gives complex ones the tools they need.

**Rejected alternatives.** "A framework for every web interface": most Aquarium interfaces are forms, tables and
status pages, where server-side HTML is faster to build and to maintain. "Forbid frameworks": some interfaces cannot
be built reasonably without one.

**Applies when.** Programs with a web interface.

---

## UI-06 Level 1: HTML, modern CSS, htmx, vanilla JS, Web Components

**Rule.**

- Server-side rendered HTML first. Vanilla JS as native ES modules and Web Components, without a build step.
- **htmx** is the only library allowed in advance, vendored into `static/vendor/` (version, license and checksum in
  `targets.toml`). Others only with proven need (for example a chart library), permissively licensed and vendored the
  same way.
- No CDNs. No inline scripts and no `on*=` attributes (CSP, SEC-08); htmx with `allowEval = false`.
- Plain CSS with custom properties; the values come from `ui.json` (UI-11).
- Biome checks and formats JS, CSS and JSON.

**Why.** On level 1 the shipped code is the written code: nothing to build, nothing to transpile, every file readable
in the browser. That keeps the interface easy to debug and the CSP strict.

**Rejected alternatives.** "CDNs": an outside dependency at runtime and a privacy leak. "jQuery or similar helpers":
modern browsers provide what they offered.

**Applies when.** Programs with a web interface.

---

## UI-07 When Tailwind (T1–T4)

**Rule.** Tailwind can do nothing CSS cannot; it pays off only from a size at which hand-written CSS is hard to keep
consistent. One criterion is enough:

| ID | Criterion | Checked |
| --- | --- | --- |
| T1 | the planned interface has at least 10 different screens or at least 20 reusable UI components | plan (estimate), confirmed after the design phase |
| T2 | interaction on level 3 (Vue app) | plan |
| T3 | measured during the build: own CSS above 1,500 lines, or the review finds three or more diverging style definitions for the same visual concept | milestone review |
| T4 | the user's explicit wish | any time |

Technique: the Tailwind **standalone program** (one binary, no Node.js) from the toolchain, also together with Vue.
Colors, spacing and fonts stay in `ui.json`; the build generates the Tailwind `@theme` block from it (not committed).
The build runs in a Dockerfile stage; the dev container runs watch mode. Only the finished CSS goes into the image.
The CSP stays `'self'`.

**Why.** Below these sizes, plain CSS with tokens stays consistent with little effort; above them, utility classes
prevent style drift.

**Rejected alternatives.** "Tailwind through npm": Node.js would be needed even without Vue. "Tailwind config as the
source of colors": the theme would have two sources (PRI-13).

**Applies when.** Programs with a web interface.

---

## UI-08 When Vue: islands first, app only by criteria (V1–V6)

**Rule.** Vue comes only when HTML, htmx and vanilla JS cannot provide the desired behaviour at a reasonable size:

| ID | Criterion | Example | Level |
| --- | --- | --- | --- |
| V1 | immediate feedback without a server round trip on every input, and the state links at least three areas of the same screen | form builder, a filter that changes several widgets live, price configurator | island |
| V2 | direct manipulation beyond a simple sortable list | drag and drop between nested containers, drawing area, diagram editor, resizing, multi-select with shortcuts | island |
| V3 | spreadsheet-like table editing | editing many cells in place, undo/redo in the browser, virtual scrolling over thousands of rows | island |
| V4 | offline capability (PWA with local data and sync) | data capture without network | app |
| V5 | more than half of the planned screens meet V1–V3 | highly interactive application | app |
| V6 | the user's explicit wish | – | island or app as wished |

**Measurement limit:** if a screen on level 1 needs more than about 300 lines of own JavaScript for state management
and re-rendering, or would need a home-made reactive mechanism, the limit is reached. A few dozen lines of vanilla JS
or a Web Component are no reason for Vue.

**Islands first:** Vue is mounted only where a criterion applies; the rest stays server-side HTML with htmx. A full
Vue app only for V4, V5 or the user's wish.

Live collaboration with server push (WebSockets) is not a Vue criterion: Waitress cannot do it, so it is an
architecture change (PRI-04 step 3) and decided as such.

**Why.** Vue solves real problems of rich interaction, but it adds a build, Node.js in the toolchain and a second
rendering model. Islands give that power only where it is needed.

**Rejected alternatives.** "React, Svelte or Angular": one framework keeps one pattern; Vue's single-file components
and progressive mounting fit the island model best. "A full SPA for every Vue use": it moves routing, auth and
rendering into the browser for screens that do not need it.

**Applies when.** Programs with a web interface.

---

## UI-09 How Vue is written

**Rule.**

- Vue 3 with Vite and TypeScript, single-file components, Composition API with `<script setup>` only.
- Precompiled templates: no `unsafe-eval`, the CSP stays `'self'`.
- Islands are mounted from the server-side HTML through a data attribute; data comes from JSON endpoints of Flask or
  Django (same use cases, same authentication, CSRF).
- Vue Router only for the app level. Pinia only when several islands or pages share state; otherwise Vue's own
  reactivity.
- Texts from the same i18n JSON files as everything else; no second translation system.
- Checks: ESLint with `eslint-plugin-vue` and `typescript-eslint`, and `vue-tsc`; Biome stays for JS, CSS and JSON.
  Switching to Biome for Vue is an ADR once its Vue support is stable.
- Tests: Vitest for components, Playwright for the interface.
- Additional npm packages only under PRI-07, with license check.

**Why.** One way to write components keeps islands written by different sessions alike. ESLint is used for Vue because
Biome's Vue support is still experimental.

**Rejected alternatives.** "Options API or mixed styles": two patterns for the same thing (ARC-08). "Runtime template
compilation": needs `unsafe-eval` in the CSP.

**Applies when.** The `vue` block is kept.

---

## UI-10 Frontend build and supply chain

**Rule.** Node.js (build and development only, never in the final image) and all npm packages are part of the
toolchain release. They are installed offline from the lock file with integrity checksums (`npm ci --offline`). The
build is its own Dockerfile stage; only the built static files go into the final image. The license audit covers every
npm package, including transitive ones, and lists them in `THIRD_PARTY_NOTICES.md`. "No build step" applies only to
level 1; levels 2 and 3 build only in the Docker build or the dev container, from the pinned toolchain.

**Why.** The npm ecosystem is the largest supply-chain risk in web development. Offline installs from verified
archives make the build reproducible and immune to compromised or vanished packages.

**Rejected alternatives.** "`npm install` in the build": the result depends on the registry on build day. "Node.js in
the final image": a large runtime that serves no purpose after the build.

**Applies when.** The `tailwind` or `vue` block is kept.

---

## UI-11 Theme from `ui.json`

**Rule.** Colors, spacing, fonts and other design tokens live only in `config/frontend/ui.json`. On level 1 the web
interface serves `theme.css` through its own route, rendered from `ui.json` at runtime and cached. With Tailwind the
build generates the `@theme` block from the same file (UI-07).

**Why.** One source for the look (PRI-13). Rendering at runtime avoids a generated file in the repository and keeps
the CSP at `'self'`.

**Rejected alternatives.** "Hand-written theme CSS": the tokens would have a second source. "A generated file in the
repository": it must be regenerated and can drift.

**Applies when.** Programs with a web interface.

---

## UI-12 Design tokens and style guide

**Rule.** The design phase (PLN-16) ends with the chosen direction written as design tokens into `ui.json`. The style
guide page `/styleguide` shows every token and every UI component; it exists only in development mode. Playwright
screenshots of the style guide are part of the interface tests.

**Why.** A style guide makes the design visible and testable in one place; agents and users check new components
against it.

**Rejected alternatives.** "Design documentation as images": it drifts from the real components.

**Applies when.** Programs with a web interface.

---

## UI-13 Status page in every web interface

**Rule.** Every web interface has a status page behind the login, showing:

- running jobs with progress (htmx),
- recent events and errors with their error IDs (ring buffer in memory, LOG-09),
- system status,
- the last backup (BAK).

The container logs go to stdout and stderr, so that the log views of Unraid, TrueNAS and Portainer show them (LOG-08).

**Why.** Users of NAS containers rarely open a terminal. The status page answers "is it working, and what went wrong?"
where they already are.

**Rejected alternatives.** "Show the log files in the browser": raw logs are hard to read; the ring buffer shows what
matters, with error IDs that point into the logs.

**Applies when.** Programs with a web interface.

---

## UI-14 Accessibility: baseline always, WCAG 2.2 AA on request

**Rule.** The baseline always applies: semantic HTML, full keyboard operation, labelled input fields, visible focus,
sufficient contrast, no information conveyed by color alone. WCAG 2.2 level AA, including a screen reader check, is
decided by the user in planning (`accessibility`). Playwright tests cover keyboard paths, focus and labels.

**Why.** The baseline costs little when built in from the start and makes the interface usable for more people. Full
AA conformance is a larger effort the user should choose knowingly.

**Rejected alternatives.** "Accessibility later": retrofitting it means reworking every component. "AA for everyone":
a significant effort that not every private tool needs.

**Applies when.** Programs with a web interface.

---

## UI-15 All user-visible text from i18n JSON; UI languages are mandatory

**Rule.** Every text a user sees (CLI messages, web pages, notifications, error messages) comes from the i18n JSON
files in `config/frontend/i18n/`. The UI languages (`ui_languages`) are a mandatory item that only the user answers
(PLN-05); German alone is allowed. Command descriptions in `--help --json` are always in English plus the UI languages
(CLI-06). Django's built-in translations stay gettext (FMT-13).

**Why.** Texts in code cannot be translated or corrected without a code change, and they drift between interfaces. The
UI language is the user's decision about their own program, so it is never assumed.

**Rejected alternatives.** "gettext for everything": a second format next to JSON, which every interface reads
natively. "English by default": the program may be meant for people who do not read English.

**Applies when.** Always.

---

## UI-16 Notifications: optional block, service provided by the user

**Rule.** If the user wants notifications (`notifications`, PLN-05), the `notifications` block sends them through
Apprise (e-mail, ntfy, Gotify, Telegram and many others). Which events notify (for example job finished, job failed,
backup failed) is set in YAML. The service and its access are provided by the user; the Apprise URLs contain
credentials and are therefore read from a Docker secret (SEC-05). The agent asks for the service as an open question
and helps set it up.

**Why.** Programs that run unattended need a way to report problems. Apprise covers almost every service through one
interface, so the program does not need a client per service.

**Rejected alternatives.** "One fixed channel (e-mail)": users already have their preferred channel. "Notification
URLs in YAML": they contain tokens and passwords.

**Applies when.** The `notifications` block is kept.

---

## UI-17 `/llms.txt` for web interfaces

**Rule.** Programs with a web interface serve `/llms.txt`: a short plain-text description for AI agents with the
program's purpose, the documentation links and the discovery chain (CLI-11). It is generated from `pyproject.toml` and
the catalog, served without login, and contains nothing the README does not publish.

**Why.** Agents that meet the program through its web address find their way to the commands and the MCP server
without guessing.

**Rejected alternatives.** "Rely on the README": an agent that only knows the URL does not see the repository.

**Applies when.** Programs with a web interface.
