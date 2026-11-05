<script setup lang="ts">
// The workbench's section (UI-12). Charts with ECharts in ChartFrame (block charts): colours, fonts and the palette
// from the tokens, aria and decal patterns on, and the data as a table below; every series in the palette's order.
import type { EChartsOption } from "echarts";
import { computed } from "vue";
import ChartFrame from "./ChartFrame.vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";

const { t, language, format } = useTexts();
const SERIES = 4;
const days = computed(() => {
  const faker = demo(language.value, 81);
  return Array.from({ length: 7 }, (_, day) => ({
    day: t("vue.workbench.sample.day", { number: day + 1 }),
    values: Array.from({ length: SERIES }, () => faker.number.int({ min: 2, max: 40 })),
  }));
});
const names = computed(() =>
  Array.from({ length: SERIES }, (_, index) => t("vue.workbench.sample.series", { number: index + 1 })),
);
const option = (): EChartsOption => ({
  legend: { top: 0 },
  grid: { top: 40, left: 40, right: 16, bottom: 30 },
  xAxis: { type: "category", data: days.value.map((day) => day.day) },
  yAxis: { type: "value" },
  series: names.value.map((name, index) => ({
    type: "bar",
    name,
    stack: "all",
    data: days.value.map((day) => day.values[index] ?? 0),
  })),
});
const columns = computed(() => [t("vue.workbench.sample.day_column"), ...names.value]);
const rows = computed(() =>
  days.value.map((day) => [{ text: day.day }, ...day.values.map((value) => ({ text: format(value) }))]),
);
</script>

<template>
  <ChartFrame
    :title="t('vue.workbench.sample.chart')"
    :option="option"
    :columns="columns"
    :rows="rows"
  />
</template>
