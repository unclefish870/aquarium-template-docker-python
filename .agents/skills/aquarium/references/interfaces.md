# Interfaces (UI)

The interfaces every program has, the web server and its processes, the Django pages, the Vue app with Bootstrap and
BootstrapVueNext, state and forms, the build, theme, workbench, status page, accessibility, texts, notifications and
the HTTP API. The tools and their rules of use are in `stack.md` (STK-02); the CLI has its own file (`cli.md`). Load
this file whenever the web interface or the API is planned, built or changed, and for the UI language question.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## UI-01 Every program: web interface, CLI and HTTP API; access from outside as a block

**Rule.** Every Aquarium program has a web interface (Django with a Vue app), the CLI (CLI-01) and the HTTP API
(UI-18), which the Vue app calls with its session. Whether other programs reach it from outside is the user's choice
(`external_access`, PLN-05): the external API with a bearer token (UI-18), the MCP server (MCP-01) and the API
reference come together as the block `external-access` (BLK-02), or none of them. There are no CLI-only programs; an
existing CLI-only program gets a web interface when it is converted (CNV), and the agent says so at the start. Domain
and use cases are the same behind every interface.

**Why.** Users of self-hosted programs expect to open them in the browser; scripts and agents use the API and MCP
when the user lets them in. One fixed set of interfaces means one tested way to build, run and secure every program;
one block for everything that comes from outside means one door the user opens or keeps shut.

**Rejected alternatives.** "A web interface only on request": two kinds of programs with two sets of rules, and most
programs grow a browser interface later anyway. "FastAPI or Flask for small programs": a second framework next to
Django (STK-07). "Access from outside in every program": a sign-in for other programs that most programs never use is
still a door to secure. "The external API, MCP and the reference each on its own": an agent over MCP and a script
over the API are the same access from outside, signed in the same way.

**Applies when.** Always.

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
  limits are constants in the code, never settings; the one exception is the optional cap `WEB_WORKERS_MAX`, empty by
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

**Applies when.** Always.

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

**Islands.** Django renders a frame: Tabler's centred page with the program's name, a mount point that names the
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
creates an access, so the island asks for the own password first unless the user confirmed it a few minutes before
(`/api/v1/confirmation`, SEC-09). It then sends a real form with the CSRF token to the authorization endpoint of
`django-oauth-toolkit`, which keeps the code, PKCE and the redirect to the client's registered address; the page's
policy lets the form's answer lead only to that address (`form-action`). "Deny" sends the client `access_denied`. No
client skips the page. Without a session it leads to the sign-in first and back with `next`. It is a sign-in page
like the others: the same frame, the same components, otherwise the same CSP.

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
the app. htmx is vendored (version, license and checksum in `targets.toml`) and runs with `allowEval = false`. One base
template carries the stylesheet, `icons.svg` (Lucide icons through `{% icon "name" %}`), htmx and the pages' small
script from the build (`frontend/src/pages/`), which only copies the error ID and shows the last theme. Below these
pages there is no native fallback: if one cannot render, Granian answers a bare 500 and the log holds the traceback.

**Why.** The islands look and behave like the app without carrying it: no code of the app loads before the sign-in,
and passwords go only to Django's endpoints. The error and maintenance pages must show when the app, the API or the
database cannot; one fixed server technique keeps them alike in every program.

**Rejected alternatives.** "Sign-in inside the Vue app": the whole app would load before the sign-in and need a
signed-out mode of its own. "The consent page of `django-oauth-toolkit` as it comes": a Django template of another
look, with no texts of the program. "Django pages with htmx for the sign-in": a second look and a second set of
components next to the app's. "A native fallback below the error pages": one more page technique for a case whose
cause the log already names.

**Applies when.** Always.

---

## UI-04 Django specifics

**Rule.**

| Topic | Django |
| --- | --- |
| Accounts | Django's accounts, each with exactly one role, a group of Django: the fixed roles `read` (the commands of level `read`), `operate` (also those of level `operate`; a new account's role) and `admin` (every command; `is_staff` and `is_superuser` follow it), and own roles, which grant the commands an administrator chose, of any level, as permissions of Django, one per catalog command, written from the catalog at the start and removed with a pruned command; every role grants what an account does for itself (its own password, preferences and second factor), and only `admin` manages accounts and roles, restores a backup and imports settings, which bring back or change both; the role is checked once for every way in (UI-18); the first account is an administrator, set first as `password_setup` decides (PLN-05); managed through catalog commands (`dir`, `new`, `edit` and `del user`, `edit password`, `dir`, `type`, `new`, `edit`, `ren` and `del role`), in the CLI, the Vue app and the API (SEC-09); with the block `external-access` every user also manages their own accesses from outside, administrators those of all users (UI-18, SEC-09); an own role the program needs from its first start comes with a data migration of its module; every text people read calls them users (German "Benutzer", the own page "My profile"/"Mein Profil"), never accounts, which many programs mean otherwise, such as a bank account; code and API fields keep `account` |
| ORM | every table of the program, with Django migrations per app (DAT-04): accounts, sessions and sign-in protection, the tables of the frame, of the blocks and of the platform in `/config/core.sqlite`, those of the program's own modules in `/config/program.sqlite` (DAT-03); the adapters use it below the ports, Spezial-SQL only where the ORM cannot (DAT-14) |
| Admin | none: every administrative function is a catalog command with the administrator level, shown in the Vue app's administration area; the tables of `django-oauth-toolkit` too are managed only through catalog commands |
| Security | Django middleware and Django's content security policy, configured and tested (SEC-08) |
| Static files | WhiteNoise (UI-10) |
| Entry | `settings.py` only translates the `Settings` object; `myprog manage …` hands only the maintenance commands `migrate`, `showmigrations`, `check` and `clearsessions` to Django and refuses every other one (such as `createsuperuser` or `changepassword`) with exit code 2 and the catalog command to use; no `manage.py` |
| Pages | the islands' frames, the error and the maintenance page of UI-03; `index.html` of the Vue app for every address below `/app/`; the API below `/api/`, the islands' sign-in endpoints included; with the block `external-access` the addresses of `django-oauth-toolkit` below `/o/` (token, consent, revocation, introspection) and the metadata below `/.well-known/` |

**Why.** Django's own mechanisms are mature and well known; using them for what they do best (accounts, sessions,
security middleware) and nothing else keeps the program's logic in its use cases.

**Rejected alternatives.** "Django's admin": it writes past the use cases (no checks, events or undo) and is a second
interface the CLI, API and MCP know nothing about. "Several roles per account, their rights added up": nobody sees at
a glance what an account may do, and an access from outside could not be held to "at most what its account may". "Own
roles that manage accounts or roles": a role could grant itself everything. "A separate `manage.py`": a second entry point next to the CLI. "`manage` passes everything on": `createsuperuser`
and `changepassword` would manage accounts past the use cases and the audit (LOG-14).
"Own values in `settings.py`": they would bypass the value precedence (FMT-11).

**Applies when.** Always.

---

## UI-05 The program interface is one Vue app

**Rule.** The whole program interface is one Vue app under `/app/`: status, jobs, schedules, backups, the
administration, the user's own account, "About" and, in development mode, the workbench (UI-12). The administration is
one entry of the sidebar: its view shows a tile per view below `/app/admin/` (users, roles, audit log, events,
metrics, settings, and with the block `external-access` the accesses of all users and the API reference), and each of
them leads back to the tiles. The app offers only what the account's role grants (UI-04): the session names the
granted commands, a view opens when the role grants the command it needs (the backups `dir backup`, the audit log `dir
audit`), the management of accounts, roles and settings only to administrators, and the administration's entry appears
once one of its tiles opens. The own account and "About" are in the account's menu; with the block `external-access`
the own profile has the page "Accesses" with the user's own accesses. "About" has the banner as its head (CLI-05), for
the eyes only. It talks to the server only through the HTTP API (UI-18). Django serves the same `index.html` for every
address below `/app/`; Vue Router with typed routes takes over. The page carries no data: the app reads the account,
the program and the mode first (`GET /api/v1/session`) and the texts (UI-15), and shows placeholders until both are
there. The session is Django's cookie (HttpOnly, SameSite=Lax); every changing call sends the CSRF token as a header;
`401` leads to the page signed out with its reason and `next` (UI-03), `412` shows "changed in the meantime, reload",
`429` shows the waiting time. While a call cannot reach the program, the app says "no connection, reconnecting", asks
`/health` until it answers and then loads its data again, without reloading the page; when the polled session reports
another program version, it offers "new version, reload" and never reloads by itself. The tabs of one browser keep
step over a `BroadcastChannel`: signing out in one signs out the others at once, and a changed preference makes them
read the session and the texts again; without the channel the polling does it. The icon (`config/frontend/icon.svg`),
the same with a red dot (`/icon-alert.svg`, the tab's icon after a failed job of the account), and with the block
`installable-app` the manifest, its icons and the service worker at `/app/sw.js`, are public like `/health`: they hold
nothing but the program's name and look. The base and the building blocks of the interface are in STK-02.

**Why.** One interface technique for the whole program: every screen is built the same way, with the same state
rules, the same components and the same tests.

**Rejected alternatives.** "Server-rendered pages with Vue islands where needed": two ways to build a screen, and the
line between them moves with every requirement. "A second app for administration": the same components twice.

**Applies when.** Always.

---

## UI-06 Styling: Tabler and its Bootstrap 5.3 through Sass

**Rule.**

- The look is Tabler's (`@tabler/core`): only its Sass, with the Bootstrap 5.3 it ships as Sass modules, built by Vite
  into one stylesheet for the Django pages and the Vue app. The package `bootstrap` is not used; Bootstrap's fixes come
  with Tabler's releases.
- **The approved parts** are the lines of `frontend/src/styles/_tabler.scss`: Bootstrap's base, one layout (vertical
  sidebar, header, page header and body, centred page, footer) and the components that the template's components wrap
  (STK-02). Nothing else of Tabler is loaded.
- **Tabler first:** for a new pattern of the interface the agent looks for it in Tabler's parts, the approved ones
  first, before it writes CSS of its own. Another part comes in by its line in `_tabler.scss`, wrapped in a component
  with a workbench section and a test (STK-06); never a second library for the same pattern.
- **Classes stay in components:** in the Vue app, Tabler's component classes (`status-dot`, `empty`, `datagrid`,
  `steps`, `card-status-top`, `bg-*-lt` and the like) appear only inside the component that wraps them (STK-02);
  views use `<StatusBadge>`, `<EmptyState>` and the rest; the islands (UI-03) use the same components. The error and
  maintenance pages have no components and write Tabler's markup themselves. Structure classes are open to every
  view: the grid with `row-cards`
  or `row-deck`, `card` and `card-body`, groups as `btn-list`, `badge-list`, `avatar-list` and `tag-list`, tables
  with `card-table` inside `table-responsive`. Utility classes only for spacing, alignment and the grid; the build
  keeps no others but Tabler's colour classes, which belong to the components, so any other utility does nothing.
- **Only existing classes:** every class comes from Tabler, from Bootstrap as Tabler ships it, or from the project's
  own partials. Class names of own components describe the component, not its look; a component's root class may be
  its name alone (`theme-switch`). Before it uses a part, the agent reads its page in `docs/reference/tabler/`
  (Tabler's documentation for the version in the lock file, with a note on how it applies here) instead of guessing
  classes. A test checks that every class of the Vue components and the Django pages exists in the stylesheet, and
  that Tabler's component classes stand only in their components.
- **Never Bootstrap's or Tabler's JavaScript** (no `data-bs-*` attributes, no classes that only their scripts use);
  behaviour comes from Vue and BootstrapVueNext (UI-07). Never Tabler's icons (Lucide is the icon set), its extra
  stylesheets or its theme attributes and settings (`data-bs-theme-primary` and the like): `ui.json` is the only
  source of the look (UI-11). The build removes Tabler's theme switches from the stylesheet.
- **One prefix:** every custom property that is not a token is named `--bs-…`. Tabler's sources write theirs
  without a prefix; the build adds Bootstrap's, which BootstrapVueNext reads too.
- Dart Sass deprecation warnings are silenced for Tabler's sources only; the project's Sass uses `@use` and builds
  without warnings.
- Own styles live in Sass partials, one per component, using only tokens (UI-11); Vue components have no `<style>`
  block. Plain CSS for layouts that Tabler does not cover: container queries and CSS grid, with tokens.

Typical mistakes from plain Bootstrap, never made: a view with a `.container` of its own instead of the app's frame
and `PageHeader`;
`me-2` between buttons instead of `btn-list`; `bg-*` instead of `bg-*-lt` on badges; own shadows or borders on cards;
colour, size, text or border utilities (`text-muted`, `fw-bold`, `w-100`, `float-end`, `border-top`); a link to a
CDN; Tabler's icon classes (`ti ti-*`).

**Why.** Tabler gives a calm, modern look for program interfaces on top of Bootstrap, whose components and colour
modes are mature and widely known; its parts (cards with figures, states, empty states, timelines) cover what a
program shows. Only its Sass, through the template's components: behaviour stays with Vue, the look with the tokens,
and every program uses the same parts the same way.

**Rejected alternatives.** "Bootstrap alone": a plain look, and every program would build cards, states and empty
states anew. "Tabler with its JavaScript, icons and theme settings": a second behaviour system next to Vue, a second
icon set and a second source of the look. "Bulma, Tailwind or Pico": second styling systems (STK-07). "Tabler's
classes in every view": the look would spread over the markup instead of living in components and tokens.

**Applies when.** Always.

---

## UI-07 Components: BootstrapVueNext

**Rule.** Every interactive element (modal, dropdown, tooltip, popover, toast, offcanvas, tabs, form fields) comes from
BootstrapVueNext. Own components exist only where BootstrapVueNext has none, built on its parts and Tabler's classes:
the app's frame (`frontend/src/app/frame/`) and the components of STK-02, each with its rule of use. A choice from many
is `ComboBox`, a thin wrapper of BootstrapVueNext's `BAutocomplete`. Two functions are used for feedback: `notify()`
shows a toast with an `aria-live` region; `confirm()` shows a dialog that, for a changing or deleting command, first
shows the result of the dry run (UI-18) and then asks. The toast of a change that can be taken back as it was offers
"Undo", which sends the old value with the version the change left (a setting, a preference, holding a schedule or
letting it run again); deleting, and every change `confirm()` asked for, has none, and an error that no view caught
shows its error ID (LOG-05). No other toast, dialog or component library is used.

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
  `useStorage`; **user preferences** that should follow the user (theme, language, table columns) are stored on the
  server through the API: settings of scope `user` (FMT-07), changed with `set … --user`; the layout of a dashboard is
  a document of the account (`edit layout`, DAT-07), which travels with its preferences.
  The server answers each signed-in account in its own language: pages, messages and texts.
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
- Checks: ESLint with `eslint-plugin-vue`, `typescript-eslint`, `eslint-plugin-vuejs-accessibility` and
  `eslint-plugin-regexp`, `vue-tsc`, and stylelint for the Sass partials; Biome for JS, CSS and JSON and for
  formatting TypeScript; type coverage, knip and dependency-cruiser (QUA-16). On the dev server,
  `vite-plugin-checker` shows what `vue-tsc` and ESLint find while the files change.
- Tests: Vitest for components and composables, with the API mocked only through MSW handlers typed from the
  generated types, with coverage (QUA-10), `fast-check` for the functions that read or format (QUA-12) and Stryker
  for the TypeScript modules (QUA-11); a warning or an error on the console fails the test that caused it.
  Playwright for the interface: every page under the real CSP, `axe-core` through the tests' own helper
  (`tests/browsing.py`, UI-14), contrast and focus measured in pixels, and screenshots against reference images per
  architecture, compared with Pillow (`tests/browser/screenshots/<architecture>/`; `--update-screenshots` writes them
  anew after a change that is meant, and a missing one is written and fails once, to be looked at).
- Imports are written out; no automatic imports.

**Why.** One way to write components keeps screens written by different sessions alike. Explicit imports keep the code
searchable and reviewable.

**Rejected alternatives.** "Options API or mixed styles": two patterns for the same thing (ARC-08). "Runtime template
compilation": needs `unsafe-eval` in the CSP. "Automatic imports": hidden dependencies and generated declaration files.

**Applies when.** Always.

---

## UI-10 Frontend build and supply chain

**Rule.** Node.js (build and development only, never in the final image) comes from its vendor with SHA-256, and the
npm packages come from the npm registry exactly as `frontend/package-lock.json` names them, with their integrity
checksums (`npm ci` in the `fetch` stage, CTR-05), after the waiting time of 5 days (`min-release-age`) and without
running package scripts. The build is its own Dockerfile stage without network; only the built static files go into the
final image.

- Built files have a content hash in their names and are listed in Vite's manifest; Django reads the manifest for
  the app's page, the stylesheet and `icons.svg`. WhiteNoise serves hashed files with
  `Cache-Control: max-age=315360000, public, immutable`; the browser's cache never keeps the app's page (`no-store`,
  SEC-08), only the service worker of the block `installable-app` keeps it as the app's shell (UI-05).
- The build writes a Brotli and a gzip copy beside each built file, and beside each file of `static/vendor/`, where
  the copy is at least 5% smaller; WhiteNoise sends Brotli, else gzip, as the browser accepts, and never compresses
  per request.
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

**Rule.** Colours, fonts, spacing, radius, shadow, durations, blur, easing and the values of motion and effects
(lifting, pressing, glass, spacing of patterns) live only in `config/frontend/ui.json`. The build
turns them into Tabler's Sass variables, for what is compiled in, and into custom properties for both colour modes,
which Tabler reads at runtime; Tabler derives its hover, light (`bg-*-lt`) and emphasis shades from them. The text on
a state colour (buttons, `--bs-*-fg`) is always the token `color-accent-text`. The dark scheme is part of `ui.json`
and becomes the dark colour mode, which follows the account's theme (`data-bs-theme` on `<html>`, set by the pages
and the app) and, without a choice, the device's setting; the build makes the packages' own dark rules follow it too.
The program's icon is `config/frontend/icon.svg`, from the
same design. At start the program still checks `ui.json` (names, values, contrast) and refuses to start on an
invalid file. The contrast pairs: text on the background and the surface; every state colour (`color-accent`,
`-muted`, `-ok`, `-info`, `-warning`, `-error`) as text on the background, the surface and its own light shade, and
`color-accent-text` on it, each at least 4.5:1; borders of fields and the focus ring at least 3:1.

**Every visible part takes its colours from tokens; none has a colour mode of its own.** The frame has its own
tokens, in both schemes: the sidebar `color-sidebar-background`, `-text`, `-muted` (its icons and group titles),
`-active` (the view shown, the program's name), `-active-background`, `-border` and `-focus` (its focus ring); the
bar `color-header-background`; headings `color-heading` and `font-heading` (the title of a view keeps the text
colour, as Tabler draws it); `color-icon` colours the icons that take the colour of their text, never those in a
button, a badge, an alert, a status or the sidebar. These tokens are optional: one that `ui.json` leaves out keeps
the sample design (the dark sidebar, the page's surface for the bar, Tabler's heading colour, the text's font, icons
in their text's colour); the sidebar's seven colours come all or none, since a light background of its own with the
dark sidebar's text would be a pair no check sees. The sidebar's colour scheme (its scroll bar) follows its background. Their pairs: the
sidebar's text, muted text and active view on its background, and the active view on the active background, 4.5:1;
its focus ring on both 3:1; headings on the background and the surface 4.5:1; text and muted text on the bar 4.5:1,
controls and the focus ring on it 3:1; icons on the background and the surface 3:1.

The tokens of the template are a sample design, the starting value of every program: the design phase (PLN-16)
replaces them with the program's own, the fonts included (STK-02).

**The modern layer** (`frontend/src/styles/_modern.scss`) is the template's own finish on Tabler's parts, on tokens
only (`ease-spring`, `duration-spring`, `lift`, `press`, `glass-blur`, `glass-opacity`, `dot-gap`, `stack-step`,
`duration-shimmer`): frosted glass for the sticky header and the menu panel of narrow screens, with a solid surface
where the browser has no `backdrop-filter`; a card that leads somewhere lifts with a gradient frame under the pointer;
a pressed button gives way (`scale` of `press`); skeletons shimmer; a dot grid lies behind empty states and the centred
page; toasts stack, newest in front, and fan out under the pointer or the focus. Lifting, pressing and stacking are
CSS on the spring's curve (`ease-spring`). Glass is never so clear that text over it falls below its contrast:
`glass-opacity` is chosen for the worst background, black or white. With reduced motion the layer moves nothing
(UI-14). A program changes the layer only through its tokens. An effect the layer lacks comes in by STK-06: built on
tokens in a partial of the program's own beside it, else the smallest maintained tool; either way with a workbench
section (UI-12).

**Why.** One source for the look (PRI-13). Tabler uses a state colour as text too (light shades, alerts, outline
buttons), so each one is checked as text; the start check catches a broken file before a user sees it. The modern
layer gives every program the same current finish without a second styling system, and its tokens let a design
direction change it without touching its rules.

**Rejected alternatives.** "Hand-written theme CSS": the tokens would have a second source. "Tabler's theme settings
or its themes stylesheet": a second source of the look beside `ui.json` (UI-06). "A text colour token beside each
state colour": more tokens, and Tabler's parts would still write the state colour as text. "A light or dark switch
for the sidebar": too coarse for a design that gives the sidebar a colour of its own, and a part in a colour mode of
its own takes every other colour from that mode, not from the design. "Effects from a package
(Animate.css, AOS, a glass kit) for what the layer covers": a second styling system beside Tabler (STK-01). "Grain from a noise image": a
`data:` address the CSP refuses (SEC-08); the dot grid is drawn with CSS. "A spotlight that follows the pointer":
JavaScript for a decoration.

**Applies when.** Always.

---

## UI-12 Design tokens and the workbench

**Rule.** The design phase (PLN-16) ends with the chosen direction written as design tokens into `ui.json`. The
workbench `/app/styleguide` is the one style guide of the program, a view of the Vue app (UI-05) in development mode
only. It shows every token in light and dark, the contrast pairs with WCAG's ratio and APCA's value (UI-14), the frame
in small (sidebar, bar and headings on their own tokens, light and dark side by side), and one
section for every tool of the package with a visible part (STK-02, STK-03), each with its tool, its building block, its rule of use and a live
example; an example that looks different in the two schemes is drawn twice, light and dark side by side. A table of
contents and a search lead to a section.

- **Development only:** only a build in the dev container has the workbench (the build switch `__WORKBENCH__` in
  `frontend/vite.config.ts`); the image's bundle holds neither the workbench nor its development packages, and outside
  development mode the program answers `/app/styleguide` with 404. Its data, the tokens and the contrast pairs as the
  server checks them, come from `GET /api/v1/workbench`, which answers only in development mode (UI-18).
- **Sections** are registered in `frontend/src/workbench/sections.ts`. The example of a building block lies in the
  block's own folder (`Workbench<Name>.vue`) and its entry between the block's markers, so that pruning the block
  removes both (BLK-03). Each section names the row of the purpose table it shows (`purpose`); a Vitest test checks
  that every row of the interface table has a section, or stands in `WITHOUT_SECTION` as a tool without a visible
  part (a building block not in the program is skipped).
- **Demo data** comes from Faker with a fixed seed per example and a fixed reference date, in the language of the
  interface, so that screenshots stay the same; a language without its Faker locale in
  `frontend/src/workbench/demo.ts` falls back to English, and a program in another language adds its locale there.
  Faker is a development package and never reaches the image.

Playwright checks every section: no CSP violation, keyboard operation, labels and names, contrast; screenshots of the
workbench are part of the interface tests. A new component or tool gets its section in the same step.

**Why.** The workbench makes the design and every shipped tool visible and testable in one place; agents and users
check new components against it. Inside the Vue app it shows the real components with the real stylesheet; built only
into development, it costs the shipped program nothing.

**Rejected alternatives.** "Design documentation as images": it drifts from the real components. "Test the tools only
where the template's pages use them": tools used only by projects would be untested. "A style guide as a Django page
beside the app": a second place that shows the components in another frame than the one they run in. "The workbench
in every build, only locked": Faker and the examples would ship in the image (SEC-13). "Random demo data": every
screenshot would differ.

**Applies when.** Always.

---

## UI-13 Status page in every program

**Rule.** The Vue app has a status page behind the login, showing:

- running jobs with progress and what each uses now (share of a core and memory of its process tree, which the
  executor measures every 5 seconds with `psutil`), the queue, and the interrupted jobs to continue,
- recent events and errors with their error IDs, from the event table (polling, UI-02),
- system status: measured cores and quota, Granian workers and threads, memory, the stage of the memory emergency
  mode, the free space of the volumes and of each external path (DAT-01; one set `read_only` never counts as
  writable),
- the last backup and where it went (BAK), with a warning when that is the disk of `/config`,
- the last 24 hours as charts: memory with the stages of the emergency mode, and jobs and requests, minute
  by minute as the worker process measured them (`GET /api/v1/activity`, a missing minute stays a gap), and the jobs
  that ended per hour by outcome, each bar leading to those jobs.

`status` in a terminal sums up the same day in two lines. The app's pages for jobs (with a job's output through
`logview`, what its process uses now or used on average and at the peak, as `type job` shows it, and with `charts` the
jobs of the last day as bars on the lanes of the slots in use at a time, the emergency stages behind them), schedules
(selection fields that write the cron string, which `timing` reads back the same way for the CLI and the app; the
command line in the one-line code editor, completed from the catalog; with `charts` the runs of the next seven days
from `upcoming` of `dir schedule`) and backups (administrators) belong to the same operation.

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
is measured, not assumed: Playwright takes every text of the workbench, in light and dark, against the pixels drawn
behind it (tints, glass and every layer below) and checks the WCAG ratio with its own calculation. WCAG exempts
disabled controls; here they take a neutral look of their own from the tokens instead of a dimmed one (full opacity, a
surface in the border colour or none, the muted text) and keep at least 3:1, their texts and the values of disabled
fields measured the same way. The focus is measured by its pixels too: each control of the
workbench drawn with and without its focus, the pixels that change by at least 3:1 cover the area of a 2px line around
it (WCAG 2.2, 2.4.13). `axe-core` checks every page of the app and of the islands, light, dark and on a phone, against
WCAG 2.2 AA and its best practices; contrast is left to the pixel measurement, and a rule is left out only for a page
with its reason in the test. WCAG 2.2 level AA, including a screen reader check, is decided by the user in planning
(`accessibility`). Playwright tests cover keyboard paths, focus and labels: Tab goes through every section of the
workbench, each stop with a visible focus and a name.

- **WCAG decides, APCA advises:** the workbench shows APCA's lightness contrast (Lc, computed with Color.js) beside
  every WCAG ratio, with its level (body text from Lc 75, content text from 60, large text from 45). The ratios of
  UI-11 are the gate; a pair that passes WCAG but stays below the Lc its text needs gets larger or heavier text, never a lower ratio.
- **Reduced motion:** with the device's setting nothing slides, springs, lifts or shimmers; position, size and
  transforms take their end at once and only a fade remains (`MotionConfig` of motion-v follows the setting, the CSS of
  the modern layer and of the components checks the media query, SortableJS gets no animation).
- **What scrolls, the keyboard reaches:** a region that scrolls, such as a wide table on a phone, carries
  `v-scrollable` (`components/scrolling.ts`): while it scrolls it is a stop of the keyboard, a named group; a command
  shown as a block (`pre.command`) wraps instead. A link inside running text is underlined, not set apart by colour
  alone.
- **Every pointer action has a keyboard way:** what is dragged can be moved with the keyboard too. A list put in order
  (block `sortable`) has a handle per entry, a toggle button: Space or Enter picks the entry up, the arrow keys, Home
  and End move it, Space or Enter puts it down, Escape puts it back; every step is announced in a live region.

**Why.** The baseline costs little when built in from the start. Measuring the drawn colours checks what the user
really sees, however Bootstrap derives its shades. APCA judges thin and small text more truthfully than WCAG 2, but it
is a draft; as advice beside the WCAG gate it improves weak pairs without moving the bar.

**Rejected alternatives.** "Accessibility later": retrofitting it means reworking every component. "Check only the
token pairs": derived shades and glass surfaces would go unchecked. "AA for everyone": a significant effort that not
every private tool needs. "APCA as the gate": a draft standard would decide what passes, and WCAG 2 ratios that users
and audits expect would no longer be guaranteed. "Drag and drop without a keyboard way": the order could not be
changed without a pointer. "Bootstrap's dimmed disabled controls": the text of a disabled primary button kept 1.3:1
and was barely readable.

**Applies when.** Always.

---

## UI-15 All user-visible text from i18n JSON; UI languages are mandatory

**Rule.** Every text a user sees (CLI messages, Django pages, the Vue app, notifications, error messages) comes from
the i18n JSON files in `config/frontend/i18n/`. The Vue app loads them once at start through `GET /api/v1/texts` and
uses its own small `t()` with the same placeholder syntax (`{name}`); numbers, dates and plurals are formatted with the
browser's `Intl`. A word counted by a number takes the form of that number in ICU's notation, in the CLI and the Vue
app alike: `{files, plural, one {# file} other {# files}}`, `#` for the number, `=0` and the like for an exact number,
`other` always; several numbers in one text each choose their own form, and the caller passes the number itself, never
a formatted string. Never a word in both forms such as `file(s)`; a structural test checks every plural block and
these forms. The texts under `offline` go into the build instead, in every UI language: the app
says with them that the program cannot be reached, when the API cannot deliver texts either; it takes the language of
the texts it loaded last. A structural test checks that every key used in `frontend/src` exists in every UI language.
The only exception are Swagger UI's own labels on the API page (UI-18). The UI
languages (`ui_languages`) are a mandatory item that only the user answers (PLN-05): English always, German as a
second language if the user wants it; without German the setup step removes `config/frontend/i18n/de.json` and the
tests that switch to German (SET-11). Command
descriptions in `--help --json` are always in English plus the UI languages (CLI-06). Django's built-in translations
stay gettext (FMT-13). A new `ui.language` applies at once in every process, wherever it was set: each one reads the
stored settings again when their version changed (FMT-07, ARC-01).

The names of Aquarium's parts are never translated: in every language a text says Steward, Watcher, Scribe, Regulator
(the capacity regulator, the memory regulator), Halo with the blade cache and the rack cache, the gateways, Sanctum,
The Glass Wall, The Aquarium Principles, Aquarium Core, Aquarium CLI and Deputy. A German sentence writes them by its
own rules (capitalized, declined: „des Watchers“), compounds with a hyphen („Web-Steward“); everyday words stay
German. So the interface, the CLI, the logs and the docs name each part the same, and a name from the screen is found
in the docs.


**Why.** Texts in code cannot be translated or corrected without a code change, and they drift between interfaces. One
source for every interface keeps the wording identical.

**Rejected alternatives.** "vue-i18n": a second translation system next to the JSON files (STK-07). "gettext for
everything": a second format next to JSON. "English by default": the program may be meant for people who do not read
English.

**Applies when.** Always.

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

**Applies when.** Always.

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
| `Level` and role | the account's one role decides (UI-04): `read` the commands of level `read`, `operate` also those of level `operate`, `admin` every command, an own role the commands it grants; an access from outside its own role, within its user's (below); checked for every call in one place, also for a job continued or a schedule's run, else 403 |
| exit code | HTTP status: 2 → 400, 3 → 500 (400 when the call's input is at fault), 4 → 502, 5 → 422, 6, 7 and 130 → 409, 1 → 500; a missing object → 404, not allowed → 403, an old version → 412 |
| confirmation (CLI-07) | `dry_run` returns the preview, `confirm: true` carries it out; without either, 400 |
| `reauthenticate` | a fresh confirmation of the own password (`POST /api/v1/confirmation`), else 403 (SEC-09); never through an access from outside |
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

The own generator writes from the catalog: the OpenAPI document (`/api/openapi.json` behind the login, and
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
- **Role.** Every access has exactly one role, chosen at creation: `read`, `operate` or an own role, **never
  `admin`**. It is the access's OAuth scope. At every call the access may run what its role grants and its user's
  role grants at that moment, never more; a user whose role shrinks takes their accesses with them. An own role with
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
  the one of the last release (the newest tag `vX.Y.Z`) with oasdiff, a change it rates breaking fails, and a breaking
  change waits for `/api/v2/`.
- **HTTPS.** An access from outside presumes HTTPS; without it the program warns plainly (SEC-07).

**API reference (block `external-access`).** The administration area of the Vue app has a page "API" that embeds
Swagger UI in one wrapper component, reading `/api/openapi.json`; there is no other Swagger route. In operation it is
read-only ("Try it out" off), in development mode "Try it out" is on. This is the only place where three exceptions
apply, and only here: Swagger UI brings React and manages its own DOM (STK-04); its own labels stay English, with a
short note in the UI languages from i18n at the top ("the API is code, its reference is in English"); its look is
brought as close to Bootstrap as possible by an own stylesheet that maps Swagger UI's classes to the tokens of
`ui.json`, in light and dark. Everything else applies in full: administrators only, CSP without loosening, a workbench
section, keyboard operation, and the contrast measurement, whose findings are fixed in that stylesheet.

**Why.** One catalog entry gives the CLI, the API, MCP, the documentation and the browser's types and checks. Nothing
is described twice, so nothing can drift. A second door to the same API lets scripts and agents do what a user may,
with no second description; each access is one thing with one role that its user can revoke, and a maintained tool
keeps the OAuth details right.

**Rejected alternatives.** "Django REST Framework or Django Ninja": a second description of every command next to the
catalog (STK-07). "API keys of our own or `djangorestframework-api-key`": an own store of secrets with its hashing,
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

A module that takes or gives files registers a **purpose** in `bootstrap.py` and leaves `transfer` as it is:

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
small file becomes large later. "A tus or Range package for Django": none is maintained well enough (R12); the parts of
the protocols the program needs are small. "Downloads as links to a static folder": no rights per purpose, and the
file would have to be copied there first.

**Applies when.** Every upload and download of the program.


---

## UI-20 Calls to other services: one way, set up in the app

**Rule.** A program that calls other services, sending them commands and reading their state over their APIs, has
the asked block `external-connections` (BLK-02, PLN-05). Every call goes the one way of `app.platform.outgoing`, the
only module that imports `httpx2`, or through its library bridges `app.platform.outgoing_requests` (`RequestsAdapter`)
and `app.platform.outgoing_httpx` (`HttpxTransport`, `AsyncHttpxTransport`, imported only by module adapters whose
library ships classic `httpx`; see STK-06); an adapter of a business module builds the request of the other API (a path
below the connection's base address, its parameters and body) and reads the answer, and the one way does the rest
(ARC-08):

- **Need and values.** What the program calls is fixed when it is built: each service is a need in
  `connections.needs` of `app_config.yaml`, with its purpose, the ways it may sign in (`none`, `bearer`, `header`,
  `basic`), the path that tells whether it answers, an optional `multiple: true` when an installation connects to
  several endpoints of the same kind (for example several bank servers or printers), and a text
  `status.connection_name.<need>` in every UI language. Where a service is and its secret belong to the installation:
  an administrator sets a single need on the page "Connections" or with `edit connection` and
  `edit connection-secret`, and adds named instances of a `multiple` need with `new connection <name> --need <need>`
  (globally unique `<name>`, never ending in `_ca`, the end of a connection's CA secret `connection_<name>_ca`); a
  named connection whose need an update no longer has as `multiple` is never called, `dir connection` lists it, and
  `del connection` removes it; the Docker secret `connection_<name>` wins over a secret set in the app, which is kept
  encrypted through `Sealer` (`app.platform.sealed`, purpose `"connections"`, SEC-05). The composition root hands the
  adapter the caller of its need (or `Connections.for_need` and `Connections.reach(name, need=...)` so a module
  chooses only among instances of its own need); a connection without its values is "not set up", and the adapter's
  command says so.
- **Only the connection's host.** A request goes to the scheme, host and port of the base address, its path below the
  base path; an absolute URL, `//`, `..` or a query in the path is refused. Redirects are followed only for `GET` and
  `HEAD`, at most three, to the same origin and never from HTTPS to HTTP. Loopback (the container itself), link-local
  (a cloud's metadata), multicast, unspecified and reserved addresses are refused after the name is resolved; private
  networks are allowed, since home services live there.
- **Limits always, buffered up to 10 MiB and streamed above.** Connecting 5 seconds, reading 30 (per connection up to
  120). `call` reads buffered answers up to `MAX_BYTES` (10 MiB by default). `stream` (context manager returning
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
  `webhook-timestamp`, `webhook-signature`), its secret shown once. Every process spools the events, the worker posts
  them every five seconds and tries a failed one again after 5 seconds, 5 and 30 minutes, 2, 5 and 10 hours, then
  logs `webhook_failed`; ended deliveries stay `connections.deliveries_keep_days` (DAT-17).
- **Only administrators, never from outside.** The commands of connections and webhooks are for administrators and
  are never reachable through an access from outside or MCP (UI-18): whoever sets an address decides where the
  program's calls go. A webhook opens no door; a service that controls the program uses the external API.
- **Tests never reach the network:** `httpx2.MockTransport` and a resolver of their own (plus a local loopback server
  with a test resolver for streaming RSS checks); structural tests keep `httpx2`, `requests` and `httpx` in their
  three bridge files (`outgoing.py`, `outgoing_requests.py`, `outgoing_httpx.py`), `outgoing_httpx` in module adapters
  only, and `verify=False` out of the code.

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
