# Guide: writing the Vue app well

How the work of `aquarium-frontend` is done well. This guide is not a rule set: the UI rules decide, the guide shows
how. The template's own code is the reference for every pattern here (ARC-08); when this guide and the code seem to
differ, the code is right and the guide is reported in the standards feedback.

The examples use a made-up module `invoices` with the catalog commands `dir invoice`, `type invoice`,
`new invoice`, `edit invoice` (versioned), `del invoice` (confirm) and `send invoice` (queued). Their calls, inputs,
results and keys are what `scripts/generate_docs.py` writes into `src/api/generated.ts`.

## 1. A view from top to bottom

```vue
<script setup lang="ts">
// The invoices of the program (F-INVOICE-01): newest first, polled, with new, change and delete where the role
// grants them. Changes send the version they were read at (UI-08).
import { FileText } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import { commands, delInvoice, dirInvoice, exportInvoice, keys } from "../api/generated";
import PageHeader from "../app/frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { readAgain, usePolling } from "../app/polling";
import { grantsOf, may } from "../app/rights";
import { sessionQuery, useTexts } from "../app/session";
import EmptyState from "../components/EmptyState.vue";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import InvoiceForm from "./InvoiceForm.vue";
import type { Invoice } from "./invoices";

const { t, format } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const grants = computed(() => grantsOf(session.data.value?.account));
const list = useQuery({
  key: computed(() => keys.dirInvoice()),
  query: ({ signal }) => dirInvoice({}, { signal }),
});
usePolling(list);
const invoices = computed(() => list.data.value?.invoices ?? []);
const editing = ref<Invoice | "new" | null>(null);
const busy = ref(false);

async function remove(invoice: Invoice): Promise<void> {
  busy.value = true;
  try {
    const done = await runConfirmed(
      commands.delInvoice,
      {
        title: t("vue.invoices.delete_title"),
        question: t("vue.invoices.delete_question", { number: invoice.number }),
        action: t("vue.invoices.delete"),
        danger: true,
      },
      (flags) => delInvoice({ number: invoice.number, ...flags }, { ifMatch: invoice.version }),
    );
    if (done !== null) {
      feedback.notify(t("invoices.deleted", { number: invoice.number }));
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await readAgain(cache, ["api", "dir_invoice"]);
  }
}
</script>

<template>
  <PageHeader :title="t('vue.invoices.title')">
    <template #actions>
      <ExportButton :export="exportInvoice" />
      <BButton v-if="may(grants, 'newInvoice')" variant="primary" @click="editing = 'new'">
        {{ t("vue.invoices.new") }}
      </BButton>
    </template>
  </PageHeader>
  <InvoiceForm v-if="editing !== null" :invoice="editing === 'new' ? undefined : editing" @done="editing = null" />
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.invoices.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <div v-else class="card">
    <EmptyState v-if="invoices.length === 0" :icon="FileText" :title="t('vue.invoices.none')" />
    <!-- the list: a plain table, or TanStack Table when it sorts or selects (guide-tables.md) -->
  </div>
</template>
```

What the example shows, each a part of the pattern:

- The comment at the top names what the view shows and the function ID it serves.
- One reading query with the generated key, polled; the view derives what it shows with `computed`.
- The four states: failed (the alert keeps the old data visible below it), loading, empty, filled.
- The changing call in `try`/`catch`/`finally`: feedback either way, the affected queries read again in `finally`,
  `busy` disables the buttons while a call runs.
- The button only for a role that grants the command; the server checks again anyway.
- `ExportButton` for the list (every list can be exported as CSV, DAT-06).

The form lives in its own component (§4), because it has its own state, checks and dry run.

## 2. Reading server data

**One query per call and input.** The key comes from `keys` and holds every input of the call; two inputs that give
different answers must give different keys, or one answer is shown for the other. A filter in the address goes into
the input and so into the key:

```ts
const input = computed<DirInvoiceInput>(() => ({
  ...(route.query.status === "open" ? { status: "open" } : {}),
  limit: limit.value,
}));
const list = useQuery({
  key: computed(() => keys.dirInvoice(input.value)),
  query: ({ signal }) => dirInvoice(input.value, { signal }),
});
```

**Pass the `signal`.** A query read again, or a view closed, aborts the call on its way; without the signal the old
answer may still arrive and the call keeps a thread of the server busy.

**Wait for what a query needs** with `enabled: () => session.data.value !== undefined`; never start a call with half
its input.

**Share a query** that several components read as a `defineQueryOptions` next to its composable, as `session.ts` does
for the session and the texts; every user then reads the same entry of the cache.

**Polling.** `usePolling(query)` only where the data changes by itself while the view is open: jobs, a status, a
list others change. A detail that changes only through this view needs no polling, only `readAgain` after its own
change. `usePolling(query, { fastest, slowest })` takes other limits in milliseconds where the default of 2 to 30 s does
not fit. Polling stops with the component; never start it outside `setup`.

**One record** of a list: the view of a single record reads its own call (`type invoice`) with the parameter of its
route. When the user comes from the list, the record is in the list's answer already; show that while the detail
loads only if the list's record has every field the view shows.

**Lists come in pages** of at most 1000 with a cursor (`after`, `next`). A view shows the first page and offers "more"
by raising `limit`, as `JobsView` does, or by reading the next page with `after`; never a loop that reads every page.
A list that may grow large is searched and sorted on the server (guide-tables.md §3).

**Errors of a reading call** stay in `query.error` and show as an alert with `problem(error, t)`; the last good data
stays visible. The connection notice of the frame covers an unreachable program; a view never says it again.

## 3. Changing server data

**The call.** Use the generated function; it sends the CSRF token, `If-Match` from `{ ifMatch }`, and turns an error
answer into `ApiError` with the server's `ErrorReport` (`message`, `error_id`, `argument`).

**Read again what the change made old.** `readAgain(cache, ["api", "dir_invoice"], ["api", "type_invoice"])`
invalidates every query whose key starts with those parts, whatever its input. Name every reading call the command
changes: the list, the detail, the status, a count in the navigation. Collect them in a constant when several actions
change the same data (`AFFECTED` in `job-actions.ts`). Await it in `finally`, so a failed change shows the current
state too.

**Feedback.** `feedback.notify(text)` for success (it goes by itself), `notify(text, "danger")` for an error (it
stays). The success text is the command's own message where the CLI has one (`t("invoices.deleted", …)`), so both
say the same. A change that can be taken back passes `undo`: a function that makes the opposite call with the version
the change left and returns its message, as `SchedulesView` does for hold and unhold.

**Confirmation** comes from the catalog, never from the view's own judgment: `runConfirmed(commands.delInvoice, …)`
asks only when the command is marked `confirm` or `reauthenticate`, shows what the dry run found (`describe` turns the
dry run's result into lines), asks for the password when the command needs it, and returns `null` when the user
canceled. A command whose danger depends on its input (a schedule whose command deletes data) runs its dry run first
and asks only when the preview is not empty (`ScheduleForm.vue`).

**Versions.** A record that several people may change carries `version`. Send it as `ifMatch`; on `412` the record
changed since it was read: never send again blindly, keep the input, say so and offer to read it again
(`FormProblems` does this for forms). Without `ifMatch` the server answers `428`: that is a bug of the view.

**Too many calls.** A command with a limit answers `429` with `retryAfter` seconds; say how long to wait and keep the
button disabled that long.

**Jobs.** A queued command answers at once with `{ job }`. Tell the user it started, with a link to the job
(`RouterLink :to="{ name: 'job', params: { job } }"`), read the job lists again, and let the polled lists show the
progress and the end. The signals of the frame tell the account when its job ended (tab title, badge, red dot); the
view adds nothing of its own for that. A result type that is either the report or a job (`BackupReport | JobQueued`)
is told apart with `"job" in answer` before use.

**Optimistic changes** are not used: the list shows what the server has, read again after the change. A change is
fast enough to wait for, and a server that refuses must not leave a wrong list behind.

## 4. Forms

```ts
const editing = props.invoice;
const form = useForm(
  newInvoiceInput,
  { customer: editing?.customer ?? "", amount: editing?.amount ?? 0, due: editing?.due ?? "" },
  (values) =>
    editing === undefined
      ? newInvoice(values)
      : editInvoice({ number: editing.number, ...values }, { ifMatch: editing.version }),
);

async function submit(): Promise<void> {
  if (await form.send()) {
    emit("done");
  }
}
```

```vue
<form class="card card-body mb-4" novalidate @submit.prevent="submit">
  <FormProblems :failure="form.failure" :changed="form.changed" @reload="emit('cancel')" />
  <BFormGroup
    :label="t('vue.invoices.customer')"
    :label-for="`${id}-customer`"
    :invalid-feedback="form.errors.customer"
    :state="form.state('customer')"
  >
    <BFormInput :id="`${id}-customer`" v-model="form.values.customer" :state="form.state('customer')" required />
  </BFormGroup>
  <!-- … -->
  <BButton type="submit" variant="primary" :disabled="form.busy">{{ t("vue.invoices.save") }}</BButton>
</form>
```

- `novalidate`: the browser's own bubbles stay off; `useForm` checks with the generated schema and writes the messages
  in the interface's language.
- `id = useId()` once per component; every field `${id}-<name>`, so two forms on one page never share an id.
- `:state` is `false` for a wrong field and `null` otherwise: no green "valid" marks.
- A field the schema does not know (a time chosen in selects that makes a cron string) is computed into the value
  before `send()`, as `ScheduleForm` does with `when`.
- Numbers: `v-model.number` gives `""` for an empty field, not `0`; the schema then reports the field, which is what
  the user should see. Never turn `""` into `0` silently.
- A choice from many is `ComboBox`; dates, times, colors and ranges are native `<input>` types (STK-02).
- Password fields take `PasswordStrength` for the hint; the server's rules decide.
- After success: close the form, notify, read the affected queries again. After `412`: keep everything (`form.changed`).
- A form that edits a record reads the record's current version from the list the user clicked; it never reads the
  record again on open, because the version is what the user saw.

## 5. Router and address

**A new route** in `src/project/routes.ts`, the project's file (QUA-14); `router.ts` belongs to Aquarium Core and
takes the project's routes in. Its name and parameters in `ProjectRouteMap`:

```ts
export type ProjectRouteMap = {
  invoices: RouteRecordInfo<"invoices", "/invoices", NoParams, NoParams>;
  invoice: RouteRecordInfo<"invoice", "/invoices/:invoice", { invoice: string }, { invoice: string }>;
};
```

and the route in `PROJECT_ROUTES`, in the order it should be matched:

```ts
{
  path: "/invoices",
  name: "invoices",
  component: InvoicesView,
  meta: {
    title: "vue.invoices.title",
    needs: "dirInvoice",
    commands: ["dirInvoice", "exportInvoice", "newInvoice", "editInvoice", "delInvoice", "sendInvoice"],
  },
},
```

`meta.title` is the key of the heading and of the browser tab; `meta.needs` hides the view from a role without the
command (the guard sends such an account to the status page); `meta.commands` lets the command palette lead to the
view for each of them. The entry in the sidebar is in `PROJECT_NAV` (`{ name: "invoices", title: "vue.invoices.title",
icon: ReceiptText }`): `AppNav.vue` shows it above the entry "System" that holds the frame's views, only to an account
whose role opens the view. A view below `/admin/` gets a tile of the administration in `PROJECT_ADMIN_TILES` instead
(`{ name: "rates", route: "rates", icon: Percent }`, its texts under `vue.admin.tiles.rates`) and
`meta.area: "admin"`, so that its head leads back (`aquarium-ui`). Both take only a view without parameters
(`FixedRoutes`): `vue-tsc` refuses the detail view `invoice` there.

**Parameters.** A route with a parameter reuses its component when only the parameter changes: `onMounted` runs once.
Read the parameter in a `computed` that feeds the query's key, and the query follows by itself:

```ts
const number = computed(() => String(route.params.invoice));
const detail = useQuery({
  key: computed(() => keys.typeInvoice({ number: number.value })),
  query: ({ signal }) => typeInvoice({ number: number.value }, { signal }),
});
```

**The address holds what a link should keep:** filters, sorting, the page, the open tab. Read it from `route.query`,
write it with `router.replace({ query: { ...route.query, status } })` (replace, so the back button does not walk
through every filter), and remove a value by setting it to `undefined`. Check a value from the address before use: it
is user input (`JobsView` accepts a state only from `STATES`).

**Never** a custom guard, a redirect loop through the status page, `next()` in a guard, `router.push` with a written
path, or `window.location` for a view of the app (only the sign-out leaves the app, through `signedOutAddress`).

## 6. Components and composables

**Cut by responsibility.** A view composes; it keeps the state and the events of what it shows itself. Take a part
into its own component when it has its own state, checks or lifecycle (a form, a dialog, a table with its column
logic, an editor), even when it is used once; keep a small part in the view when a component would only pass values
through. File length is a hint to look, not a reason to split.

**Props and events.**

- `const props = defineProps<{ invoice?: Invoice }>()`; defaults with `withDefaults`, a default object or array as a
  factory (`() => []`), never one shared literal.
- An optional boolean prop is `false` when it is not given, never `undefined`; if "not given" means something, make
  it a union of strings.
- `defineEmits<{ done: [report: InvoiceReport]; cancel: [] }>()` with named, typed payloads; an event is declared, or
  Vue passes it on to the root element as a second listener.
- `defineModel<string>()` only for a value the parent and the child both change (`CodeEditor`, `ComboBox`); a form's
  values stay in its `useForm`.
- `defineExpose` only for an imperative action a parent must call (focus, scroll); everything else is props and
  events.
- A component that wraps a BootstrapVueNext component and forwards attributes to an inner element sets
  `defineOptions({ inheritAttrs: false })` and binds `v-bind="$attrs"` where they belong.

**Slots.** `#name` for named slots, `defineSlots` with typed props for a scoped slot, a wrapper element only when the
slot has content (`v-if="$slots.footer"`), fallback content for an optional slot (`PageHeader` has the slot
`actions`).

**provide/inject** for something a whole subtree needs and the middle only passes on: a typed `InjectionKey`, the
provider at the nearest common ancestor, readonly state plus actions, and a helper that throws when the provider is
missing (`useTexts()` with `TEXTS`). Call `provide` and `inject` in `setup`, before any `await`.

**Composables** (`use…`, in the module's `.ts` file or `src/app/`):

- They return what their users need, often readonly state and named actions; internal handles stay inside.
- Inputs that may be a value, a ref or a getter are typed `MaybeRefOrGetter<T>` and read with `toValue()` inside the
  `computed`, the key or the watcher, never once at the top (then they would never update). `useJobList(filter)` is
  the reference. A callback stays a plain function type.
- Optional settings come as one options object with defaults (`usePolling(query, { fastest, slowest })`).
- Everything they start (timers, listeners, polling, channels) ends with `onScopeDispose`.
- Shared state of the whole app is a Pinia setup store, not a module-level `reactive`; a setup store returns all its
  state.
- A pure calculation is a plain exported function, tested without Vue (`progress()`, `timingText()`).

**Directives** only for DOM behavior that fits no component, as `v-scrollable` does; they clean up in `unmounted`.

## 7. Vue's pitfalls

| Pitfall | Do instead |
| --- | --- |
| destructuring a `reactive` object or a store loses reactivity | read `state.x`, use `toRefs`, or `storeToRefs(store)` for a store's state |
| `watch(state.count, …)` watches a number, not the property | `watch(() => state.count, …)` |
| a ref inside an array, a `Map` or a `Set` is not unwrapped | `.value` there |
| `computed` that changes state, calls the server or emits | pure `computed`; the side effect in a watcher |
| `list.sort()` or `.reverse()` in a `computed` changes the source | `toSorted()`, `toReversed()` or a copy |
| `v-for` without a stable key, or the index as key | the record's ID as `:key` |
| `v-if` and `v-for` on one element | a filtered `computed`, or `v-if` on a wrapper |
| a template ref read before mount or after `v-if` removed it | `useTemplateRef`, checked for `null`; read in `onMounted` or after `nextTick()` |
| the DOM read right after a state change | `await nextTick()` |
| a watcher whose call returns after a newer one | cancel the older one in `onCleanup` (or let the query key do it) |
| a watcher, a lifecycle hook, `provide` or a composable after an `await` in a function | register them synchronously in `setup`; do the async work inside |
| `===` between a reactive proxy and its original | compare IDs |
| a library instance (editor, chart) in `reactive` | `shallowRef` or a plain variable |
| `useAttrs()` in a watcher | it is not reactive: make the attribute a prop |
| `.prevent` and `.passive` together, modifiers in the wrong order | `@click.stop.prevent` reads left to right; a shortcut goes through `shortcuts.ts` |
| `v-model` and a `value` attribute on one field | the initial value in the model only |
| `v-model` on text while an input method composes (Chinese, Japanese) | react to `change` or use the composed value; never filter keystrokes |
| `<Transition>` around several elements or without `key` | one element with a `key`; motion follows STK-02 and reduced motion |

## 8. TypeScript

**Types come from one place.** Results, inputs and catalog facts are in `generated.ts`; take parts of them with
indexed types (`InvoiceList["invoices"][number]`, `Invoice["state"]`). A type written again by hand drifts from the
server at the next change of the command.

**Unions instead of loose fields.** A state with a few values is a union of string literals, and a map over it is
checked complete with `satisfies Readonly<Record<State, …>>` (`BADGE` in `jobs.ts`); a switch over it ends with a
`never` check.

**Narrow, do not assert.** `error instanceof ApiError`, `"job" in answer`, `typeof value === "string"`; JSON from
outside the generated client (the islands' start values, a `BroadcastChannel` message) is `unknown` until checked.
`noUncheckedIndexedAccess` makes `list[0]` possibly `undefined`: handle it (`?? fallback`, an early return), never
silence it with `!`.

**When a check fails**, model the type: a precise annotation, a guard, a generic that keeps the relation between input
and output. Not allowed: `any`, `as unknown as T`, an unjustified `as T`, `@ts-ignore`, `@ts-nocheck`, an
`eslint-disable` of a type rule, a weaker `tsconfig.json`. A package that ships no types gets a declaration of only
what the program uses, with a comment that names its source (`src/sortable/sortablejs.d.ts`); a wrong declaration
gets the narrowest local fix with a comment that names why and when it can go. A cast in the
template (`$event as Timing["every"]`) is fine where BootstrapVueNext types an event wider than the options it was
given.

**Events and DOM.** A handler of a native event names its type (`(event: KeyboardEvent) => …`) and checks its target
(`event.target instanceof HTMLElement`).

**Type coverage** counts every `any` that slips in through a library; keep it at 99% and above with explicit types at
the edge of such a library.

## 9. Performance

Correct first, then fast, and measured: the build's treemap (`scripts/vue.py treemap`), the web vitals the app reports
(`dir metric`), the browser's profiler.

- **Load on use** what only some views need: `defineAsyncComponent(() => import("…"))` for a heavy component,
  `component: () => import("…")` for a rare view. ECharts, CodeMirror and Swagger UI are in chunks of their own
  already; `tests/integration/test_vue_bundles.py` keeps every built file below its limit and fails when an entry
  loads such a chunk up front.
- **Long lists** are virtual from about 200 rows (guide-tables.md §5).
- **Stable inputs:** a `computed` that returns a new object every time makes every child render again; return the same
  object when nothing changed, and keep table columns and features constant.
- **Few components per row** in a long list; plain elements where a component adds nothing.
- `v-memo` only where the profiler shows a list that renders too often, with every value the row shows in its
  dependencies; `v-once` for content that never changes.
- Polling is cheap with `ETag`; never shorten its limits to make the interface feel faster.

## 10. Errors in the app

`main.ts` starts `startErrorReports(app)`: errors no view caught go to the server's log with an error ID that the
frame shows. A view still catches what it can explain: a refused call becomes a message (`problem()`), a failed reading
query an alert. Never `catch {}` that swallows an error, never `console.log` or `debugger` left in code (ESLint refuses both; `console.warn` and `console.error` stay allowed); a warning or an error on
the console fails the test that caused it (UI-09).

## 11. The islands and the pages' script

The islands (`src/islands/`) are the sign-in, the setup and the signed-out page, and with `external-access` the
consent page: Vue components of their own bundle, mounted by `islands/main.ts` on the page Django renders. They get
their start values from the page as JSON (`readStart`), their texts through `provide(TEXTS, …)` (so `useTexts()`
works), and call the API only through `islands/calls.ts`. They use the app's components, never code of `src/app/`
(dependency-cruiser refuses it), never htmx. The script of the error and maintenance pages (`src/pages/main.ts`)
only shows the last theme and copies an error ID. A new island is a decision of the template, not of a program: the
islands are a fixed set (a structural test checks them, UI-03).
