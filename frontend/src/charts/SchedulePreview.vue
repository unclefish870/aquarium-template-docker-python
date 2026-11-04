<script setup lang="ts">
// The runs of the next seven days (DAT-16, block charts): a row per schedule that is on, a mark per run, on a time axis
// with a line per day, so that crowded hours show before they come. The server names the runs (`upcoming` of
// `dir schedule`); the table lists them too. The schedules page loads this file only with the block charts.
import type { CustomSeriesRenderItemAPI } from "echarts";
import { computed } from "vue";
import type { ScheduleList } from "../api/generated";
import { useTexts } from "../app/session";
import ChartFrame from "./ChartFrame.vue";
import "./charts.scss";
import type { Cell } from "./frame";
import type { ChartTokens } from "./tokens";

type Schedule = ScheduleList["schedules"][number];

const props = defineProps<{ schedules: readonly Schedule[] }>();

const WEEK = 7 * 24 * 3_600_000;
// Runs the table names per schedule; the chart shows them all.
const LISTED = 5;

const { t, format, language } = useTexts();
const shown = computed(() => props.schedules.filter((schedule) => schedule.upcoming.length > 0));
const start = computed(() => Math.min(...shown.value.map((s) => Date.parse(s.upcoming[0] ?? "")), Date.now()));
const runs = computed(() =>
  shown.value.flatMap((schedule, row) => schedule.upcoming.map((at) => ({ row, at: Date.parse(at) }))),
);
const day = computed(() => new Intl.DateTimeFormat(language.value, { weekday: "short", day: "numeric" }));
const moment = computed(
  () =>
    new Intl.DateTimeFormat(language.value, { weekday: "short", hour: "2-digit", minute: "2-digit" }),
);

/** A narrow mark of its row's height, so that runs close together stay apart. */
function drawn(_params: unknown, api: CustomSeriesRenderItemAPI) {
  const [x, y] = api.coord([api.value(1), api.value(0)]) as number[];
  const height = (api.size?.([0, 1]) as number[])[1] ?? 0;
  return {
    type: "rect" as const,
    shape: { x: (x ?? 0) - 1, y: (y ?? 0) - height * 0.3, width: 3, height: height * 0.6 },
    style: api.style(),
  };
}

function option(tokens: ChartTokens) {
  return {
    grid: { top: 16, left: 96, right: 24, bottom: 32 },
    xAxis: {
      type: "time" as const,
      min: start.value,
      max: start.value + WEEK,
      splitNumber: 7,
      splitLine: { show: true },
      axisLabel: { formatter: (at: number) => day.value.format(at), hideOverlap: true },
    },
    yAxis: { type: "category" as const, inverse: true, data: shown.value.map((schedule) => schedule.name) },
    tooltip: {
      trigger: "item" as const,
      formatter: (params: unknown) => {
        const run = runs.value[(params as { dataIndex: number }).dataIndex];
        const schedule = run === undefined ? undefined : shown.value[run.row];
        return run === undefined || schedule === undefined
          ? ""
          : `${schedule.name}: ${moment.value.format(run.at)}\n${schedule.line}`;
      },
    },
    series: [
      {
        id: "runs",
        name: t("vue.charts.week_title"),
        type: "custom" as const,
        clip: true,
        renderItem: drawn,
        encode: { x: 1, y: 0 },
        itemStyle: { color: tokens.accent },
        data: runs.value.map((run) => [run.row, run.at]),
      },
    ],
  };
}

const columns = computed(() => [t("vue.charts.schedule"), t("vue.charts.runs"), t("vue.charts.next_runs")]);
const rows = computed<Cell[][]>(() =>
  shown.value.map((schedule) => [
    { text: schedule.name },
    { text: format(schedule.upcoming.length) },
    {
      text: schedule.upcoming
        .slice(0, LISTED)
        .map((at) => moment.value.format(Date.parse(at)))
        .join(", "),
    },
  ]),
);
</script>

<template>
  <ChartFrame
    v-if="shown.length > 0"
    :title="t('vue.charts.week_title')"
    :option="option"
    :columns="columns"
    :rows="rows"
  />
</template>
