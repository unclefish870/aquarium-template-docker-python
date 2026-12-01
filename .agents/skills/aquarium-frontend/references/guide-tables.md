# Guide: tables and long lists

How lists and tables of the Vue app are built with TanStack Table 9 and TanStack Virtual. This guide is not a rule set:
STK-02 decides which tool serves which list, the guide shows how. References in the code:
`src/workbench/sections/TableExample.vue` (sorting), `src/workbench/sections/VirtualExample.vue` and
`src/logview/LogView.vue` (virtual rows), the list of components in `src/app/views/AboutView.vue`.

## 1. Which kind of list

| The list | Build it as |
| --- | --- |
| rows only to read, in the server's order | a plain `<table>` (`JobsView`, `BackupsView`) |
| the user sorts by a column, chooses columns, selects rows, groups or expands | TanStack Table with the features it uses |
| from about 200 rows, or a log | TanStack Virtual, alone or under TanStack Table |
| a few records with many facts each | cards in a list (`SchedulesView`) |
| an order the user decides | `SortableList` of the block `sortable` (`aquarium-ui`) |

Every table sits in `<div v-scrollable class="table-responsive">` inside a card, with `class="table card-table
table-vcenter"`, a `<caption class="visually-hidden">` and `scope="col"` on every head cell. An empty list shows
`EmptyState` instead of the table, never an empty table body.

## 2. An interactive table

```ts
const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { alphanumeric: sortFn_alphanumeric, datetime: sortFn_datetime },
});
const column = createColumnHelper<typeof features, Invoice>();
const columns = column.columns([
  column.accessor("number", { header: () => t("vue.invoices.number"), sortFn: "alphanumeric" }),
  column.accessor("due", {
    header: () => t("vue.invoices.due"),
    sortFn: "datetime",
    cell: (info) => format(new Date(info.getValue())),
  }),
]);
const table = useTable({
  features,
  columns,
  data: invoices,                      // the computed over the query, never invoices.value
  getRowId: (row) => row.number,       // the record's ID, never the index
});
```

- **Register only what the table uses.** Each feature brings its API, its state and its code; a missing method means
  a missing feature, never a cast. A feature that needs another comes after it in the same `tableFeatures()` call
  (`columnSizingFeature` before `columnResizingFeature`, `columnFilteringFeature` before `globalFilteringFeature`). The
  row model of a feature is its `create*RowModel()` slot; comparators and filters are slots too (`sortFns`,
  `filterFns`), each imported singly.
- **Stable inputs.** `features` and `columns` are built once in `setup`; `data` is a `computed` or a ref. An array
  made anew on every render (an inline `.filter()`, a `?? []` inside the options) makes the table compute its models
  again and again. Use one constant empty array for the fallback.
- **Heads follow the language:** `header: () => t(…)` as a function, so a change of language shows at once.
- **Cells** format with `format()` and `t()`; a cell that needs a component renders it through `FlexRender`. Call the
  methods on their object (`row.getValue("due")`); a method taken out of its object loses it.
- **`getRowId`** from the record's ID. The polled list is a new array after every change; with index IDs a selection
  or an expanded row would move to another record when one row comes or goes.
- **Render** `table.getHeaderGroups()` and `table.getRowModel().rows` with `<FlexRender :header="header" />` and
  `<FlexRender :cell="cell" />`; `row.getAllCells()` without the column visibility feature,
  `row.getVisibleCells()` with it.

**A sortable head** is a button inside the `<th>`, which carries `aria-sort` (`ascending`, `descending`, `none`), with
an arrow icon `aria-hidden="true"`; the button's text is the head itself (`TableExample.vue`).

**Reading table state** happens where Vue tracks it: in the template, a `computed` or a watcher
(`computed(() => table.atoms.sorting.get())`). A value read once at the top of `setup` never changes.

**State the address should keep** (the sort of a list a link should reproduce) is owned outside the table: the value
from `route.query` in `state`, and the matching `onSortingChange` that resolves the updater and writes the address:

```ts
const sorting = computed<SortingState>(() => sortingFrom(route.query.sort));
const table = useTable({
  features,
  columns,
  data: invoices,
  state: computed(() => ({ sorting: sorting.value })),     // the computed, never .value
  onSortingChange: (next) => {
    const value = typeof next === "function" ? next(sorting.value) : next;
    void router.replace({ query: { ...route.query, sort: sortText(value) } });
  },
});
```

One owner per piece of state: the table itself (default), or `state` with its callback, never both halves missing.

## 3. In the browser or on the server

The table may sort, filter and page in the browser only when it has the **whole** list: the answer's `next` is `null`.
A list that can grow past one page (the default is 100, the most 1000) is sorted, filtered and searched by the server:

- The `dir` command takes the filter and the order as arguments (`--status`, `--sort`, `--reverse`, `--since`,
  `--until`, CLI-06); a missing one is added to the command (`aquarium-backend`), not computed in the browser.
- The view keeps the choice in the address, puts it into the call's input and so into the query's key (guide-web-app
  §2), and passes the answer to the table with `manualSorting: true` (and `manualFiltering`, `manualPagination` for
  what the server does). These flags only tell the table not to do it itself; they ask the server for nothing.
- Pages come by cursor: offer "more" (a higher `limit`) or the next page by `after`. There is no page count, so no
  "page 3 of 12".
- Fuse.js searches only small lists already loaded (STK-02); a search in the program's data is a server argument.

Sorting only the loaded page of a longer list shows a wrong order as if it were right: never.

## 4. Selection and actions on rows

- Selection needs `rowSelectionFeature` and `getRowId`. Each row's checkbox has a label that names the row (visually
  hidden where the row says it); the head's checkbox selects the rows in view and shows "some" as indeterminate.
- The number of selected rows and the actions for them stand above the table; actions offer only what the role grants
  (`may()`).
- An action on several rows needs a command that takes several records; plan it in the catalog (`aquarium-backend`)
  rather than a loop of single calls in the browser, which can stop halfway. It is confirmed once, with every record
  it touches in the dry run's preview.
- After the action, read the list again and drop selected IDs that are gone.

## 5. Long lists with TanStack Virtual

```ts
const scroller = ref<HTMLElement | null>(null);
const virtualizer = useVirtualizer(
  computed(() => ({
    count: rows.value.length,
    getScrollElement: () => scroller.value,
    estimateSize: () => ROW,
    getItemKey: (index) => rows.value[index]?.id ?? index,
    overscan: 10,
  })),
);
```

- The options are a `computed`, so the count follows the data; a plain object would keep the first count.
- Under a table, the rows are the table's final rows (`table.getRowModel().rows`), never the raw data, so sorting and
  filtering show.
- Virtual measures; the layout is ours: a scroll box of fixed height (a class in the module's Sass partial), a spacer
  with `:style="{ height: `${virtualizer.getTotalSize()}px` }"`, each row positioned with
  `:style="{ transform: `translateY(${item.start}px)` }"`. These two geometry bindings are the use `:style` is for.
- The scroll box takes the focus (`tabindex="0"`) and names its content (`role="list"` with `aria-label`, rows
  `role="listitem"`), so it scrolls with the keyboard and a screen reader knows what it is.
- Rows of different heights are measured (`measureElement`), as the page "About" does.
- A log view is `LogView` (ansi_up inside TanStack Virtual); never a second log component.
- Reading more while scrolling asks only when the last rows come into view, `next` is not `null` and no read is on
  its way.

## 6. Testing a table

Vitest mounts the view with MSW answers from the generated types and checks what the user sees: the rows in their
order after a click on a head, `aria-sort` on the head, the empty state, the selection count, the call with the
server's sort when the list has more pages. A virtual list is tested in the browser test, where real heights exist;
jsdom has no layout (`aquarium-testing`).
