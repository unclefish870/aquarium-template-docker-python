<script setup lang="ts">
// The jobs of the last day on a time axis (UI-13): a bar per job from its start to its end, on the lanes
// of the slots in use at a time, coloured by how it ended, behind them the stages of the memory emergency mode. A bar,
// or a link in its table, leads to the job. The jobs page loads this file on its own, so that ECharts comes only with the chart.
import { useQuery } from "@pinia/colada";
import type { CustomSeriesRenderItemAPI, CustomSeriesRenderItemParams } from "echarts";
import { computed } from "vue";
import { useRouter } from "vue-router";
import { dirJob, keys } from "../api/generated";
import { usePolling } from "../app/polling";
import { useTexts } from "../app/session";
import { DAY, minuteOf, stages, useActivity } from "./activity";
import ChartFrame from "./ChartFrame.vue";
import type { Cell } from "./frame";
import { type Bar, lanes, together } from "./timeline";
import type { ChartTokens } from "./tokens";

// The most jobs one call lists; a day with more shows the newest.
const LIMIT = 1000;

const { t, language } = useTexts();
const router = useRouter();
const activity = useActivity();
const now = computed(() => activity.data.value?.samples.at(-1)?.at ?? new Date().toISOString());
const since = computed(() => new Date(Date.parse(now.value) - DAY).toISOString());
// The day ends at the last measurement: asked once the measurements answered, not first by the browser's clock.
const ended = useQuery({
  key: () => keys.dirJob({ ended_after: since.value, limit: LIMIT }),
  query: ({ signal }) => dirJob({ ended_after: since.value, limit: LIMIT }, { signal }),
  enabled: () => activity.status.value !== "pending",
});
const running = useQuery({
  key: keys.dirJob({ status: "running" }),
  query: ({ signal }) => dirJob({ status: "running" }, { signal }),
});
usePolling(running);

const end = computed(() => Date.parse(now.value));
const bars = computed(() =>
  lanes(together(ended.data.value?.jobs ?? [], running.data.value?.jobs ?? []), end.value - DAY, end.value),
);
const count = computed(() => Math.max(1, ...bars.value.map((bar) => bar.lane + 1)));
const clock = computed(() => new Intl.DateTimeFormat(language.value, { hour: "2-digit", minute: "2-digit" }));
const time = (at: number) => clock.value.format(at);
const lane = (index: number) => t("vue.charts.slot", { slot: index + 1 });
const label = (bar: Bar) => t("jobs.title", { job: bar.job, task: bar.what });

function colour(tokens: ChartTokens, state: Bar["state"]): string {
  if (state === "finished") {
    return tokens.ok;
  }
  if (state === "failed") {
    return tokens.error;
  }
  return state === "running" ? tokens.accent : tokens.control;
}

/** A bar of its lane's height, at least a few pixels wide, so that a short job still shows. */
function drawn(_params: CustomSeriesRenderItemParams, api: CustomSeriesRenderItemAPI) {
  const [x, y] = api.coord([api.value(1), api.value(0)]) as number[];
  const [right] = api.coord([api.value(2), api.value(0)]) as number[];
  const height = (api.size?.([0, 1]) as number[])[1] ?? 0;
  return {
    type: "rect" as const,
    shape: { x, y: (y ?? 0) - height * 0.3, width: Math.max((right ?? 0) - (x ?? 0), 3), height: height * 0.6 },
    style: api.style(),
  };
}

function option(tokens: ChartTokens) {
  const bands = stages((activity.data.value?.samples ?? []).map(minuteOf)).map((band) => [
    { xAxis: band.from, name: t("vue.charts.stage", { stage: String(band.stage) }) },
    { xAxis: band.to },
  ]);
  return {
    grid: { top: 16, left: 72, right: 24, bottom: 32 },
    xAxis: {
      type: "time" as const,
      min: end.value - DAY,
      max: end.value,
      axisLabel: { formatter: (at: number) => time(at), hideOverlap: true },
    },
    yAxis: {
      type: "category" as const,
      inverse: true,
      data: Array.from({ length: count.value }, (_, index) => lane(index)),
    },
    tooltip: {
      trigger: "item" as const,
      formatter: (params: unknown) => {
        const bar = bars.value[(params as { dataIndex: number }).dataIndex];
        return bar === undefined
          ? ""
          : `${label(bar)}\n${time(bar.from)}–${time(bar.to)}, ${t(`jobs.state.${bar.state}`)}`;
      },
    },
    series: [
      {
        id: "jobs",
        name: t("vue.charts.timeline_title"),
        type: "custom" as const,
        clip: true,
        cursor: "pointer",
        renderItem: drawn,
        encode: { x: [1, 2], y: 0 },
        data: bars.value.map((bar) => ({
          value: [bar.lane, bar.from, bar.to, bar.job],
          itemStyle: { color: colour(tokens, bar.state) },
        })),
        markArea: {
          silent: true,
          itemStyle: { color: tokens.focus, opacity: 0.18 },
          label: { color: tokens.text, position: "insideTop" as const },
          data: bands as never,
        },
      },
    ],
  };
}

function open(part: { dataIndex: number }): void {
  const bar = bars.value[part.dataIndex];
  if (bar !== undefined) {
    void router.push({ name: "job", params: { job: bar.job } });
  }
}

const columns = computed(() => [
  t("vue.charts.job"),
  t("vue.charts.slot_column"),
  t("vue.charts.from"),
  t("vue.charts.to"),
  t("vue.charts.state"),
]);
const rows = computed<Cell[][]>(() =>
  bars.value.map((bar) => [
    { text: label(bar), to: { name: "job", params: { job: bar.job } } },
    { text: lane(bar.lane) },
    { text: time(bar.from) },
    { text: time(bar.to) },
    { text: t(`jobs.state.${bar.state}`) },
  ]),
);
</script>

<template>
  <ChartFrame
    :title="t('vue.charts.timeline_title')"
    :option="option"
    :columns="columns"
    :rows="rows"
    @select="open"
  />
</template>
