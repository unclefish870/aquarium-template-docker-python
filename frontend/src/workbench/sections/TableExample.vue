<script setup lang="ts">
// An interactive table with TanStack Table (STK-02): a click on a column's head sorts by it, again the other way;
// the head says the order to screen readers (aria-sort) and shows it with an arrow. A table only to read stays a
// plain <table>.
import { ArrowDown, ArrowUp, ArrowUpDown } from "@lucide/vue";
import {
  createColumnHelper,
  createSortedRowModel,
  FlexRender,
  rowSortingFeature,
  sortFn_alphanumeric,
  sortFn_datetime,
  tableFeatures,
  useTable,
} from "@tanstack/vue-table";
import { computed } from "vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";
import { vScrollable } from "../../components/scrolling";

interface Row {
  name: string;
  city: string;
  jobs: number;
  since: Date;
}

const { t, language, format } = useTexts();
// Only the features the table uses, and only the comparators its columns name (TanStack Table 9).
const features = tableFeatures({
  rowSortingFeature,
  sortedRowModel: createSortedRowModel(),
  sortFns: { alphanumeric: sortFn_alphanumeric, datetime: sortFn_datetime },
});
const column = createColumnHelper<typeof features, Row>();
const rows = computed<Row[]>(() => {
  const faker = demo(language.value, 51);
  return Array.from({ length: 8 }, () => ({
    name: faker.person.fullName(),
    city: faker.location.city(),
    jobs: faker.number.int({ min: 0, max: 900 }),
    since: faker.date.past(),
  }));
});
// Fixed columns, as Table 9 wants them; the heads are functions, so they follow the interface's language.
const columns = column.columns([
  column.accessor("name", { header: () => t("vue.workbench.sample.name"), sortFn: "alphanumeric" }),
  column.accessor("city", { header: () => t("vue.workbench.sample.city"), sortFn: "alphanumeric" }),
  column.accessor("jobs", { header: () => t("vue.workbench.sample.jobs"), cell: (info) => format(info.getValue()) }),
  column.accessor("since", {
    header: () => t("vue.workbench.sample.since"),
    sortFn: "datetime",
    cell: (info) => format(info.getValue()),
  }),
]);
const table = useTable({ features, columns, data: rows });

const order = (direction: false | "asc" | "desc") =>
  direction === "asc" ? "ascending" : direction === "desc" ? "descending" : "none";
</script>

<template>
  <div v-scrollable class="table-responsive">
    <table class="table table-vcenter mb-0">
      <caption class="visually-hidden">
        {{ t("vue.workbench.sample.table") }}
      </caption>
      <thead>
        <tr v-for="group in table.getHeaderGroups()" :key="group.id">
          <th
            v-for="header in group.headers"
            :key="header.id"
            scope="col"
            :aria-sort="order(header.column.getIsSorted())"
          >
            <button type="button" class="btn btn-link p-0" @click="header.column.toggleSorting()">
              <FlexRender :header="header" />
              <ArrowUp v-if="header.column.getIsSorted() === 'asc'" class="icon ms-1" aria-hidden="true" />
              <ArrowDown v-else-if="header.column.getIsSorted() === 'desc'" class="icon ms-1" aria-hidden="true" />
              <ArrowUpDown v-else class="icon ms-1 text-secondary" aria-hidden="true" />
            </button>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in table.getRowModel().rows" :key="row.id">
          <td v-for="cell in row.getAllCells()" :key="cell.id">
            <FlexRender :cell="cell" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
