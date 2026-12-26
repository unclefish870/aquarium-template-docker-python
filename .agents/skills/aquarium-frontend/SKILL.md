---
name: aquarium-frontend
description: "The Vue app of an Aquarium program and how its code is written: where a view goes, server state with Pinia Colada and the generated client, polling, changes with confirmation and versions, forms with useForm, interface state, the typed router, components and composables, TanStack tables and long lists, TypeScript, text keys, the islands' code, build and checks. Use when: working in `frontend/`, adding or changing a view, a form's logic, a table, a list, a dialog's logic, a composable, a route or a text key, wiring a new catalog command into the interface, or a frontend check fails. Not for: how it looks and is used: layout, styles, icons, colors, wording on screen, the design phase (aquarium-ui), the API and its commands (aquarium-backend), test levels and gates (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-frontend

How the one Vue app under `/app/` is written, and the code of the islands and of the Django pages' script. The app is
a client of the program's own HTTP API: everything it shows comes through the generated client, everything it changes
goes back through a catalog command, and the server decides (UI-05, UI-18).

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. How a screen looks, the components' rules of use, the workbench and accessibility are
in `aquarium-ui`; the commands, the API and the jobs in `aquarium-backend`; the tools and their purposes in
`aquarium-stack` (STK-02, STK-04).

## 1. Where things are

| Place in `frontend/` | Holds | You add there |
| --- | --- | --- |
| `src/api/` | `generated.ts` (types, calls, Zod schemas, query `keys`, `commands`), `http.ts` (the one `fetch`), `base.ts` (`address()`) | nothing by hand; `scripts/dev scripts/generate_docs.py` writes `generated.ts` |
| `src/app/` | `main.ts`, `App.vue`, `router.ts`, the frame (`frame/`), the base views (`views/`), their composables (`jobs.ts`, `schedules.ts` …), `form.ts`, `feedback.ts`, `polling.ts`, `rights.ts`, `session.ts` | nothing: Aquarium Core's; a module's routes go to `src/project/routes.ts` |
| `src/project/routes.ts` | the project's views: `PROJECT_ROUTES`, their typed names `ProjectRouteMap`, the sidebar's `PROJECT_NAV` (a file of the project, QUA-14) | **every route of a business module** (§2) |
| `src/<module>/` | the part of a module of the program: its views, components and one composable file, like `src/connections/` | **every view of a business module** (§2) |
| `src/components/` | the template's own components on Tabler's parts (STK-02) | a component two modules need |
| `src/islands/`, `src/pages/` | the islands' own bundle (sign-in, setup, signed out); the script of the Django error and maintenance pages | rarely; never code of the app (dependency-cruiser) |
| one folder per building block | `two-factor/`, `dashboard/`, `panes/` … with a `Workbench*.vue` each | only inside the block, between its markers (BLK) |
| `src/styles/`, `src/workbench/` | Sass partials; the style guide | `aquarium-ui` |
| `tests/` | Vitest, mirroring `src/`; `server.ts` (MSW), `app/mount.ts` | a test file per view and composable |
| `build/`, `vite.config.ts` | Vite plugins of the build | rarely, with the build tests |

File names: components `PascalCase.vue`, everything else `kebab-case.ts`, a component's test `Name.test.ts` (a
structural test checks it). Imports are written out.

## 2. A function in the interface, step by step

A catalog command exists first (`aquarium-backend`); the generated client then already has its call, its input schema,
its result type, its query key and its catalog facts. What stays (`docs/architecture.md`, "A new function"):

1. **Place:** the view in `src/<module>/<Name>View.vue`; its logic that is no UI (formatting, derived states,
   permission checks on a record) as plain functions in `src/<module>/<module>.ts`, its reading in one composable
   there (`use<Module>List`, like `useJobList`). A button for an existing view goes into that view. A new folder
   gets its owner in `config/build/blocks.toml`, `[project]`: `frontend/src/<module>/**` and `frontend/tests/<module>/**`
   (BLK-03; a structural test fails without it).
2. **Route** in `src/project/routes.ts`, the project's file (never `router.ts`, which belongs to Aquarium Core): name
   and path in `ProjectRouteMap`, the route in `PROJECT_ROUTES` with `meta.title` (a text key), `meta.needs` (the
   command the role must grant) or `meta.admin`, `meta.area` below `/admin/` or `/account/`, and `meta.commands` with
   every command the view offers, so that the command palette leads there (UI-05); its entry in the sidebar in
   `PROJECT_NAV`.
3. **Reading** with `useQuery` over the generated call and its key, polled where the data changes (§3).
4. **Changing** through the generated call with confirmation, version and feedback (§3), a form with `useForm` (§4).
5. **States:** loading (`SkeletonLines`), empty (`EmptyState`), failed (`BAlert` with `problem()`), and the view's
   head `PageHeader` with its actions (STK-02). No view without all four.
6. **Texts** in `config/frontend/i18n/en.json` and every UI language, app-only texts under `vue.<view>.<name>` (§9).
7. **Tests** first, with the criterion IDs: Vitest for the view and the composable over MSW handlers, the browser
   test for the page (`aquarium-testing`), its address in `PROJECT_PAGES` of `tests/support/project_pages.py` (the CSP,
   axe and label checks reach only the pages listed there and in `APP_PATHS`); a new component also a workbench section (`aquarium-ui`, UI-12).
8. **Checks:** `scripts/dev scripts/vue.py check`, `scripts/dev scripts/vue.py related <file>`, then the gate of the
   step (§11).

## 3. Server state: read, poll, change

Server data lives only in Pinia Colada; the view never copies it into a `ref` (UI-08, STK-04).

```ts
const list = useQuery({
  key: computed(() => keys.dirInvoice(filter.value)),  // the generated key, with every input
  query: ({ signal }) => dirInvoice(filter.value, { signal }),
});
usePolling(list);                                       // only where the data changes while the view is open
const invoices = computed(() => list.data.value?.invoices ?? []);
```

- **Reading:** the key always holds every input of the call, the `signal` always goes to the call. A query that needs
  something first waits with `enabled: () => …`. A query several places share is a `defineQueryOptions` next to its
  composable (`sessionQuery`, `definitionQuery`).
- **Polling** with `usePolling(query)` (UI-02): it slows down while nothing changes, pauses in a hidden tab and asks at
  once when the tab comes back; the `ETag` makes an unchanged answer a `304` and the same object. Never `setInterval`,
  never a custom loop.
- **Changing:** call the generated function, then `readAgain(cache, ["api", "dir_invoice"], …)` for every reading call
  the change makes old (`useJobActions` names them in `AFFECTED`). The message goes through `useFeedback().notify()`,
  an error through `notify(problem(error, t), "danger")`; a change that can be taken back passes its `undo`.
- **Confirmation:** a command marked `confirm` or `reauthenticate` in the catalog runs through `runConfirmed(commands.x,
  {title, question, action, danger}, (flags) => x({...input, ...flags}), describe)`: dry run, preview, password, then
  the real call. Never a custom dialog, never `window.confirm`.
- **Versions:** a record the catalog marks `versioned` is changed with `{ ifMatch: record.version }`; `412` means it
  changed meanwhile: keep the input, offer to reload (`useForm` does it, `form.changed`). `429` carries `retryAfter`.
- **Jobs:** a `queued` command answers with `{ job }` (`JobQueued`); say that it started, link the job view
  (`{ name: "job", params: { job } }`) and let `useJobList` show its progress. Never wait in the view for its end.
- **Rights:** a button shows only when `may(grants, "newInvoice")` (`rights.ts`); the server checks again. Records
  that belong to someone are checked like `stoppable()` in `jobs.ts`.

Details, the full view as an example and the common mistakes: [guide-web-app.md](references/guide-web-app.md) §1–§3.

## 4. Forms

Every form uses `useForm(schema, initial, submit)` from `src/app/form.ts` with the generated input schema
(`newInvoiceInput`) on BootstrapVueNext fields: `form.values` for `v-model`, `form.state(name)` for `:state`,
`form.errors[name]` for the message, `form.failure` for what belongs to no field, `form.busy`, `form.changed` (412),
`form.send()` and `form.reset()`. The browser checks what the server checks; the server's `ErrorReport` lands on its
field by `argument`. Each field has a label with `for` and an id from `useId()`. Never a second validation, never a
hand-written schema (UI-08). A form that sends a dry run first follows `ScheduleForm.vue`. Guide §4.

## 5. Interface state, address and preferences

| Kind | Place |
| --- | --- |
| what the server holds | Pinia Colada (§3) |
| open panels, a selection, a dialog that many views reach | a Pinia setup store (`defineStore("name", () => …)`, like `useFeedback`) |
| a filter, a sort, a page, the open tab of a list | the address: `route.query`, changed with `router.replace` (like `JobsView`): a reload and a link keep it |
| state of one component | `ref`/`reactive` in that component |
| comfort of this device (a folded sidebar) | `useStorage` |
| a preference that follows the user (theme, language, columns) | a setting of scope `user` through `set … --user` (FMT-07) |

No program data in `localStorage`, `sessionStorage` or IndexedDB (STK-04).

## 6. Router

Routes are typed: every name with its path and parameters in `RouteNamedMap` (the project's in `ProjectRouteMap` of
`src/project/routes.ts`, which `router.ts` takes in), so `vue-tsc` checks every
`{ name, params }`. Navigate by name, never by a written path. The one guard (`beforeEach`) checks `meta.admin` and
`meta.needs` against the session; add none of your own. A view whose route has a parameter watches it
(`watch(() => route.params.invoice, …)` or a computed key): the router reuses the component between two values. Views
that are large and rare load on use (`component: () => import(…)`), like the API reference. Guide §5.

## 7. Components and composables

- `<script setup lang="ts">`, then `<template>`; no `<style>` (styles are Sass partials, UI-06); no Options API (it is
  switched off in the build).
- Props down, events up: `const props = defineProps<{…}>()` with `withDefaults` for defaults, `defineEmits<{ done:
  [report: InvoiceReport] }>()`, `defineModel` for a true two-way value. A prop is never changed.
- Derive with `computed`; watch only for side effects; a watcher that starts a call cancels the previous one.
- A composable is called at the top of `setup`, never after an `await`, in a callback or a condition; it returns the
  state and actions its users need and cleans up what it started (`onScopeDispose`).
- Plain functions for pure logic (formatting, permission checks, derived states): testable without Vue.
- Shared state of a subtree through `provide`/`inject` with a typed `InjectionKey` and a helper that fails when the
  provider is missing (`useTexts()`).
- A library instance (an editor, a chart) in a `shallowRef` or a plain variable, never in `reactive`.
- Heavy parts only some views need come with `defineAsyncComponent` (`CodeEditor`, charts).

The reasons, examples and the full list of Vue's pitfalls: guide §6–§7.

## 8. Tables and long lists

A table only to read stays a plain `<table class="table card-table table-vcenter">` in a `table-responsive` with
`v-scrollable`; an interactive one (sorting, selection, column choice) uses TanStack Table 9 with `useTable` and only
the features it registers (`src/workbench/sections/TableExample.vue`); a list from about 200 rows, and every log, uses
TanStack Virtual. Sorting and filtering happen in the browser only when the whole list is loaded (`next` is `null`);
otherwise the server sorts and filters, and the inputs go into the call and its key (STK-02). How:
[guide-tables.md](references/guide-tables.md).

## 9. Texts

Every word on screen comes from `useTexts()`: `t(key, params)`, `format(value)` for numbers and dates (UI-15). App-only
texts are `vue.<view>.<name>`; a text the CLI shows too keeps the CLI's key (`schedules.created`). A written-out key
is checked by a structural test; a key built at run time (`` t(`jobs.state.${state}`) ``) is not, so keep such
families small, typed from a union, and test that each member has its text. Plural forms in ICU notation, the number
passed as a number. The names of Aquarium's parts are never translated (UI-15).

## 10. TypeScript

Strict, with `noUncheckedIndexedAccess`; type coverage at least 99% (`npm run types`). Types come from
`generated.ts` (`type Invoice = InvoiceList["invoices"][number]`), never written again by hand. Narrow with checks,
`in`, `instanceof` and discriminated unions; `unknown` at the edges. No `any`, no `as unknown as`, no `@ts-ignore`, no
`!` without a comment that names the invariant; an exception names its reason and is the narrowest possible. Guide §8.

## 11. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/vue.py dev` | Vite's dev server with hot reload in front of `serve`, one origin (UI-10) |
| `scripts/vue.py build` | the build exactly as in the image; needed for the browser tests |
| `scripts/vue.py check` | ESLint, stylelint, `vue-tsc`, type coverage, knip, dependency-cruiser |
| `scripts/vue.py related <file>` | the Vitest tests that import a file |
| `scripts/vue.py test` | all Vitest tests with coverage |
| `scripts/vue.py mutation <file>` | Stryker on one module |
| `scripts/vue.py treemap` | `frontend/reports/treemap.html`: what each built file holds |
| `scripts/generate_docs.py` | the generated client after a catalog change |

Never Vitest by hand from the project root (it writes `node_modules/` there); never `npx` for a tool that is not in
`frontend/node_modules`. A package is added only with `npm install --save-exact` in the dev container after
`aquarium-stack` allowed it (STK-06).

## 12. Rules of this area

| Rule | In one sentence |
| --- | --- |
| UI-01 | Every program has the web interface, the CLI and the HTTP API; access from outside is the block `external-access` |
| UI-05 | The program interface is one Vue app under `/app/`, talking to the server only through the HTTP API |
| UI-08 | Server state in Pinia Colada, interface state in Pinia, preferences on the server, forms with `useForm` |
| UI-09 | Vue 3 with `<script setup lang="ts">`, typed routes, VueUse `core`, the frontend checks and tests |
| UI-10 | Node only in the build, npm from the lock file, hashed files, compressed copies, the dev server |
| UI-15 | Every visible text from the i18n JSON files; UI languages are a mandatory item |

All in [rules-web-app.md](references/rules-web-app.md). Close by: UI-02 polling, UI-03 islands, UI-18 API (in
`aquarium-backend`); UI-06, UI-07, UI-11–UI-14 (in `aquarium-ui`); STK-02, STK-04 (in `aquarium-stack`); SEC-08 the
CSP (in `aquarium-security`).

## 13. Traps

| Habit from elsewhere | Here |
| --- | --- |
| `fetch`, axios, VueUse `useFetch`, a `ref` filled in `onMounted` | the generated call inside `useQuery` (UI-08) |
| TanStack Query names: `queryKey`, `queryFn`, `useQueryClient` | Pinia Colada: `key`, `query`, `useQueryCache`, `invalidateQueries({ key })`, keys from `keys` |
| a written address `"/api/v1/…"`, `"/app/…"` | the generated call, `router.push({ name })`, `address()`; ESLint refuses written addresses (SEC-07) |
| `setInterval` that reloads, WebSockets, Server-Sent Events | `usePolling` (UI-02) |
| `window.confirm`, a custom modal before deleting | `runConfirmed` with the dry run (UI-07) |
| vee-validate, FormKit, a Zod schema written by hand | `useForm` with the generated schema (UI-08) |
| vue-i18n `$t`, a word in the template | `useTexts().t` and a key in every language (UI-15) |
| Vuex, an option store, `createGlobalState` | a Pinia setup store, only for interface state |
| `<style scoped>`, inline colors, `:style` for the look | Sass partials and tokens; `:style` only for computed geometry (UI-06) |
| `v-html`, Markdown rendered to HTML | interpolation only (SEC-08) |
| Options API, `this`, mixins | `<script setup>`; the build switches the Options API off |
| reactive props destructure (`const { title } = defineProps()`) | `const props = defineProps()` and `withDefaults`, as the template's components do (ARC-08) |
| `next()` in a navigation guard | the one guard of `router.ts`; a guard returns its answer |
| Vue Router 4 `unplugin-vue-router` / `vue-router/auto` | Vue Router 5 built-in typed routes via `declare module "vue-router" { interface TypesConfig { RouteNamedMap: { … } } }` in `src/app/router.ts` (UI-09); a module's names in `ProjectRouteMap` of `src/project/routes.ts`, which `router.ts` adds |
| Zod 3: `error.errors`, `z.ZodIssue`/`issue.type`, `z.ZodObject<any>`, default JIT | Zod 4: `z.config({ jitless: true })` (required by the strict CSP, set in `generated.ts`), `error.issues`, `z.core.$ZodIssue` with `issue.origin`, plain `z.ZodObject` |
| TanStack Table 8: `useVueTable`, `getCoreRowModel()`, `getSortedRowModel()`, `sortingFn`, `table.getState()`, `onStateChange`, pinning `left`/`right`, `<FlexRender :render :props>` | Table 9: `useTable` with `tableFeatures({…})`, `create*RowModel()` slots, `sortFn`, `table.atoms.<slice>.get()`, one callback per slice, `start`/`end`, `<FlexRender :cell>` |
| `.eslintrc`, `rollupOptions.output.manualChunks` | `eslint.config.js` (flat), `rolldownOptions.output.codeSplitting.groups` (Vite 8) |
| an icon set from a CDN, a font service | `@lucide/vue`, self-hosted fonts (STK-02) |
| a spinner while a page loads | `SkeletonLines` (STK-02) |

## 14. Never

- Data from the server copied into a `ref`, a store or the browser's storage.
- A call without the generated client, a written address, a `fetch` outside `src/api/http.ts`.
- A change without reading the affected queries again, without feedback, or a queued command awaited in the view.
- A text, a format or a plural written in code.
- A tool outside the purpose table, a second way for a purpose of the package (STK-05).
- A library that changes DOM Vue renders, outside the two wrappers STK-04 names.
- Code of the app in an island or in the pages' script; a block that imports another block.
- `any`, `@ts-ignore`, an `eslint-disable` to get past a check.

## 15. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-web-app.md](references/rules-web-app.md) | every change in `frontend/`, the UI language question: the binding rules |
| [references/guide-web-app.md](references/guide-web-app.md) | writing a view, a form, a composable, a route, a store; reading or changing server data; TypeScript questions; a Vue pitfall |
| [references/guide-tables.md](references/guide-tables.md) | an interactive table, sorting, filtering, selection, paging, a long list or a log view |
| [references/guide-languages.md](references/guide-languages.md) | a language besides English and German, for the interface or the documents: in the setup step or later |
