# The web app (UI)

The interfaces every program has, the one Vue app, its state, data and forms, how Vue is written, the frontend build and supply chain, and the texts in every UI language. The tools and their rules of use are in `aquarium-stack` (STK-02). Load this file whenever the web interface is planned, built or changed, and for the UI language question.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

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

---

## UI-05 The program interface is one Vue app

**Rule.** The whole program interface is one Vue app under `/app/`: status, jobs, schedules, backups, the
administration, the signed-in user's account, "About" and, in development mode, the workbench (UI-12). The sidebar holds
the program's own views first and below them one entry "System", which unfolds to the views of the frame: status,
jobs, schedules, backups, the settings and the administration; it unfolds by itself while one of them is shown. The
administration is one entry there: its view shows a tile per view below `/app/admin/` (users, roles, audit log,
events, metrics, and with the block `external-access` the accesses of all users and the API reference), and each of
them leads back to the tiles. The app offers only what the account's role grants (UI-04): the session names the
granted commands, a view opens when the role grants the command it needs (the backups `dir backup`, the audit log `dir
audit`), the management of accounts, roles and settings only to administrators, and the administration's entry appears
once one of its tiles opens. The profile and "About" are in the account menu; with the block `external-access` the
profile has the page "Accesses" with the user's accesses. "About" has the banner as
its head (CLI-05), for the eyes only. It talks to the server only through the HTTP API (UI-18). Django serves the same
`index.html` for every address below `/app/`; Vue Router with typed routes takes over. The page carries no data: the app
reads the account, the program and the mode first (`GET /api/v1/session`) and the texts (UI-15), and shows placeholders
until both are there. The session is Django's cookie (HttpOnly, SameSite=Lax); every changing call sends the CSRF token
as a header; `401` leads to the page signed out with its reason and `next` (UI-03), `412` shows "changed in the
meantime, reload", `429` shows the waiting time. While a call cannot reach the program, the app says "no connection,
reconnecting", asks `/health` until it answers and then loads its data again, without reloading the page; when the
polled session reports another program version, it offers "new version, reload" and never reloads by itself. The tabs of
one browser keep step over a `BroadcastChannel`: signing out in one signs out the others at once, and a changed
preference makes them read the session and the texts again; without the channel the polling does it. The icon
(`config/frontend/icon.svg`), the same with a red dot (`/icon-alert.svg`, the tab's icon after a failed job of the
account), and with the block `installable-app` the manifest, its icons and the service worker at `/app/sw.js`, are
public like `/health`: they hold nothing but the program's name and look. The base and the building blocks of the
interface are in STK-02.

**Why.** One interface technique for the whole program: every screen is built the same way, with the same state
rules, the same components and the same tests.

**Rejected alternatives.** "Server-rendered pages with Vue islands where needed": two ways to build a screen, and the
line between them moves with every requirement. "A second app for administration": the same components twice.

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
- **Forms** use the program's own composable `useForm` on BootstrapVueNext fields: values, validation with the Zod
  schemas the generator writes from the catalog, field errors, and server errors mapped from `ErrorReport` to their
  fields. The server stays authoritative.
- Changing calls send `If-Match` with the version of the record; on `412` the form keeps the user's input and offers
  to reload.

**Why.** Every kind of state has one place, so no screen keeps its own copy of server data that drifts. Schemas
generated from the catalog mean the browser checks exactly what the server checks.

**Rejected alternatives.** "Pinia for everything": server data would be cached by hand in every store. "vee-validate
or FormKit": they duplicate `useForm` and lag behind the Zod version (STK-07). "Hand-written validation rules in the
browser": a second source next to the catalog.

---

## UI-09 How Vue is written

**Rule.**

- Vue 3 with Vite and TypeScript, single-file components, Composition API with `<script setup lang="ts">` only.
- Precompiled templates: no `unsafe-eval`, the CSP stays `'self'`.
- Vue Router with typed routes; route names are checked by `vue-tsc`.
- VueUse `core` for browser behavior (keyboard, clipboard, visibility, media queries, title); `integrations` only for
  `useSortable` and what BootstrapVueNext needs. `useFetch`, `useAxios` and `useEventSource` are never used.
- The rules of STK-04 apply: native first, the DOM belongs to Vue, fixed places for state, reduced motion.
- Checks: ESLint with `eslint-plugin-vue`, `typescript-eslint`, `eslint-plugin-vuejs-accessibility` and
  `eslint-plugin-regexp`, `vue-tsc`, and stylelint for the Sass partials; Biome for JS, CSS and JSON and for
  formatting TypeScript; type coverage, knip and dependency-cruiser (QUA-16). On the dev server,
  `vite-plugin-checker` shows what `vue-tsc` and ESLint find while the files change.
- Tests: Vitest for components and composables, with the API mocked only through MSW handlers typed from the
  generated types, with coverage (QUA-10), `fast-check` for the functions that read or format (QUA-12) and Stryker
  for the changed TypeScript modules (QUA-11), the last two by the user's choice for the project's own code; a
  warning or an error on the console fails the test that caused it.
  Playwright for the interface: every page under the real CSP, `axe-core` through the tests' own helper
  (`tests/support/browsing.py`, UI-14), contrast and focus measured in pixels, and screenshots against reference images per
  architecture, compared with Pillow (`tests/browser/screenshots/<architecture>/`; `--update-screenshots` writes them
  anew after a change that is meant, and a missing one is written and fails once, to be looked at).
- Imports are written out; no automatic imports.

**Why.** One way to write components keeps screens written by different sessions alike. Explicit imports keep the code
searchable and reviewable.

**Rejected alternatives.** "Options API or mixed styles": two patterns for the same thing (ARC-08). "Runtime template
compilation": needs `unsafe-eval` in the CSP. "Automatic imports": hidden dependencies and generated declaration files.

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
languages (`ui_languages`) are a mandatory item that only the user answers (PLN-05): English always and first,
German ready as a second language if the user wants it, and any other language Django knows, which the project adds
itself; without German the setup step removes `config/frontend/i18n/de.json` and the tests that switch to German
(SET-11). A language besides English and German is wired by the setup step like German: its texts file as a copy of
the English one, which a step of the plan translates, the type `Language`, the choice of `ui.language` and its entry in
`config/build/blocks.toml`; a structural test checks that every language is in each of these places
([guide-languages.md](guide-languages.md)). Command
descriptions in `--help --json` are always in English plus the UI languages (CLI-06). Django's built-in translations
stay gettext (FMT-13). A new `ui.language` applies at once in every process, wherever it was set: each one reads the
stored settings again when their version changed (FMT-07, ARC-01).

The names of Aquarium's parts are never translated: in every language a text says Steward, Watcher, Regulator (the
capacity regulator, the memory regulator), Halo with the blade cache and the rack cache, the gateways, Sanctum, The
Glass Wall, The Aquarium Principles, Aquarium Core, Aquarium CLI, Deputy and the names of the variant's own processes. A
German sentence writes them by its own rules (capitalized, declined: „des Watchers“), compounds with a hyphen
(„Web-Steward“); everyday words stay German. So the interface, the CLI, the logs and the docs name each part the same,
and a name from the screen is found in the docs.


**Why.** Texts in code cannot be translated or corrected without a code change, and they drift between interfaces. One
source for every interface keeps the wording identical.

**Rejected alternatives.** "vue-i18n": a second translation system next to the JSON files (STK-07). "gettext for
everything": a second format next to JSON. "English by default": the program may be meant for people who do not read
English. "English and German only": a program for people of another language could not speak to them.
