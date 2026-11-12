<script setup lang="ts">
// One chart (STK-02): a figure with its caption, the chart on the tokens of ui.json, and its data as a
// table, which a button shows (UI-14): screen readers and keyboards get the same numbers as the eyes, and ECharts adds
// its own description of the chart through aria. A click on a part of the chart is passed on as `select`.
import { BButton } from "bootstrap-vue-next";
import type { EChartsOption } from "echarts";
import { computed, ref, useId } from "vue";
import { useTexts } from "../app/session";
import { VChart } from "./echarts";
import type { Cell } from "./frame";
import { baseOption, type ChartTokens, useChartTokens, useStill } from "./tokens";
// Its own styles, wherever it is shown: the workbench draws it without the status page.
import "./charts.scss";
import { vScrollable } from "../components/scrolling";

const props = defineProps<{
  title: string;
  /** The chart's own option; axes, legend and tooltip are merged into the base of the tokens. */
  option: (tokens: ChartTokens) => EChartsOption;
  columns: readonly string[];
  rows: readonly (readonly Cell[])[];
  /** Charts of the same group show their tooltips together, for example on one time axis. */
  group?: string;
}>();

const emit = defineEmits<{ select: [part: { seriesId?: string; dataIndex: number }] }>();

const { t } = useTexts();
const id = useId();
const tokens = useChartTokens();
const still = useStill();
const table = ref(false);

/** The parts of an axis the base styles; a chart's own part, such as a label's formatter, keeps the base's colour. */
const AXIS_PARTS = ["axisLine", "axisTick", "axisLabel", "splitLine", "nameTextStyle"];

/** Whether the chart has more than one series; a single one is named by the caption, and needs no legend. */
function several(option: EChartsOption): boolean {
  const series = option.series;
  return Array.isArray(series) && series.length > 1;
}

/** The base and the chart's option, the chart's winning, axes merged one by one and part by part. A legend shows
 * only for several series, at the top unless the chart places it, never over the axis below. */
const merged = computed<EChartsOption>(() => {
  const base = baseOption(tokens.value, still.value);
  const own = props.option(tokens.value);
  const axes = (name: "xAxis" | "yAxis") => {
    const list = own[name];
    if (list === undefined) {
      return base[name];
    }
    const styled = base[name] as Record<string, object>;
    return ((Array.isArray(list) ? list : [list]) as Record<string, object>[]).map((axis) => ({
      ...styled,
      ...axis,
      ...Object.fromEntries(AXIS_PARTS.map((part) => [part, { ...styled[part], ...axis[part] }])),
    }));
  };
  return {
    ...base,
    ...own,
    legend: { show: several(own), top: 0, ...(base.legend as object), ...(own.legend as object) },
    tooltip: { ...(base.tooltip as object), ...(own.tooltip as object) },
    xAxis: axes("xAxis"),
    yAxis: axes("yAxis"),
  } as EChartsOption;
});

function clicked(part: { seriesId?: string; dataIndex: number }): void {
  emit("select", { seriesId: part.seriesId, dataIndex: part.dataIndex });
}
</script>

<template>
  <figure class="chart-frame">
    <figcaption class="h6">
      {{ title }}
    </figcaption>
    <VChart
      class="chart"
      :option="merged"
      :group="group"
      :init-options="{ renderer: 'canvas' }"
      autoresize
      @click="clicked"
    />
    <BButton
      variant="link"
      size="sm"
      class="px-0"
      :aria-expanded="table"
      :aria-controls="`${id}-table`"
      @click="table = !table"
    >
      {{ table ? t("vue.charts.hide_table") : t("vue.charts.show_table") }}
    </BButton>
    <div
      v-show="table"
      :id="`${id}-table`"
      v-scrollable
      class="table-responsive chart-table"
    >
      <table class="table table-sm">
        <caption class="visually-hidden">
          {{ title }}
        </caption>
        <thead>
          <tr>
            <th v-for="column in columns" :key="column" scope="col">
              {{ column }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in rows" :key="index">
            <td v-for="(cell, column) in row" :key="column">
              <RouterLink v-if="cell.to !== undefined" :to="cell.to">
                {{ cell.text }}
              </RouterLink>
              <template v-else>
                {{ cell.text }}
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </figure>
</template>
