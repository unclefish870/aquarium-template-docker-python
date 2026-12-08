<script setup lang="ts">
// The charts of the status page (UI-13): the last day minute by minute, memory with the emergency mode above, jobs
// and requests below on the same time axis, and the jobs that ended per hour. A bar, or a link in its table, leads to
// the jobs of that hour and outcome. The status page loads this file on its own.
import { computed } from "vue";
import { useRouter } from "vue-router";
import type { StatusReport } from "../api/generated";
import { useTexts } from "../app/session";
import { DAY, line, minuteOf, quarters, stages, useActivity } from "./activity";
import ChartFrame from "./ChartFrame.vue";
import { type Cell, tooltipText } from "./frame";
import type { ChartTokens } from "./tokens";

type Hours = StatusReport["last_day"]["jobs"];
type Outcome = "finished" | "failed" | "stopped";

const props = defineProps<{ jobs: Hours }>();

const OUTCOMES: readonly Outcome[] = ["finished", "failed", "stopped"];
const HOUR = 3_600_000;

const { t, format, language } = useTexts();
const router = useRouter();
const activity = useActivity();
const minutes = computed(() => (activity.data.value?.samples ?? []).map(minuteOf));
const end = computed(() => minutes.value.at(-1)?.at ?? Date.now());
const clock = computed(
  () => new Intl.DateTimeFormat(language.value, { hour: "2-digit", minute: "2-digit" }),
);
const time = (at: number) => clock.value.format(at);
const percent = (value: number | null) =>
  value === null ? "–" : t("vue.charts.percent", { value: format(Math.round(value * 10) / 10) });
const count = (value: number | null) => (value === null ? "–" : format(value));

function timeAxis() {
  return {
    type: "time" as const,
    min: end.value - DAY,
    max: end.value,
    axisLabel: { formatter: (at: number) => time(at), hideOverlap: true },
  };
}

function memory(tokens: ChartTokens) {
  const bands = stages(minutes.value).map((band) => [
    { xAxis: band.from, name: t("vue.charts.stage", { stage: String(band.stage) }) },
    { xAxis: band.to },
  ]);
  return {
    color: [tokens.accent, tokens.focus],
    legend: { top: 0, type: "scroll" },
    grid: { top: 40, left: 56, right: 56, bottom: 32 },
    xAxis: timeAxis(),
    yAxis: { type: "value" as const, min: 0, max: 100, axisLabel: { formatter: (value: number) => percent(value) } },
    tooltip: { trigger: "axis" as const, formatter: tooltipText(time, (_id, value) => percent(value)) },
    series: [
      {
        id: "memory",
        name: t("vue.charts.memory"),
        type: "line" as const,
        showSymbol: false,
        data: line(minutes.value, (minute) => minute.memory),
        markArea: {
          silent: true,
          itemStyle: { color: tokens.focus, opacity: 0.18 },
          label: { color: tokens.text, position: "insideTop" as const },
          data: bands as never,
        },
      },
      {
        id: "pressure",
        name: t("vue.charts.pressure"),
        type: "line" as const,
        showSymbol: false,
        lineStyle: { type: "dashed" as const },
        data: line(minutes.value, (minute) => minute.pressure),
      },
    ],
  };
}

function load(tokens: ChartTokens) {
  return {
    color: [tokens.accent, tokens.control, tokens.muted],
    legend: { top: 0, type: "scroll" },
    // Lower than the others: the names of the two axes stand between the legend and the chart.
    grid: { top: 56, left: 56, right: 56, bottom: 32 },
    xAxis: timeAxis(),
    yAxis: [
      { type: "value" as const, minInterval: 1, name: t("vue.charts.jobs_axis") },
      { type: "value" as const, minInterval: 1, name: t("vue.charts.requests_axis"), splitLine: { show: false } },
    ],
    tooltip: { trigger: "axis" as const, formatter: tooltipText(time, (_id, value) => count(value)) },
    series: [
      {
        id: "running",
        name: t("vue.charts.running"),
        type: "line" as const,
        step: "end" as const,
        showSymbol: false,
        data: line(minutes.value, (minute) => minute.running),
      },
      {
        id: "waiting",
        name: t("vue.charts.waiting"),
        type: "line" as const,
        step: "end" as const,
        showSymbol: false,
        lineStyle: { type: "dashed" as const },
        data: line(minutes.value, (minute) => minute.waiting),
      },
      {
        id: "requests",
        name: t("vue.charts.requests"),
        type: "line" as const,
        yAxisIndex: 1,
        showSymbol: false,
        lineStyle: { type: "dotted" as const },
        data: line(minutes.value, (minute) => minute.requests),
      },
    ],
  };
}

const starts = computed(() => props.jobs.map((hour) => Date.parse(hour.hour)));

function ended(tokens: ChartTokens) {
  const colors: Record<Outcome, string> = { finished: tokens.ok, failed: tokens.error, stopped: tokens.control };
  return {
    legend: { top: 0, type: "scroll" },
    grid: { top: 40, left: 56, right: 24, bottom: 32 },
    xAxis: { type: "category" as const, data: starts.value.map(time) },
    yAxis: { type: "value" as const, minInterval: 1 },
    tooltip: {
      trigger: "axis" as const,
      formatter: tooltipText(
        (index) => time(starts.value[index] ?? 0),
        (_id, value) => count(value),
      ),
    },
    series: OUTCOMES.map((outcome) => ({
      id: outcome,
      name: t(`vue.charts.${outcome}`),
      type: "bar" as const,
      stack: "jobs",
      itemStyle: { color: colors[outcome] },
      cursor: "pointer",
      data: props.jobs.map((hour) => hour[outcome]),
    })),
  };
}

/** The jobs of one hour and outcome, as the jobs page lists them. */
function jobsOf(index: number, outcome: Outcome) {
  const from = starts.value[index] ?? 0;
  return {
    name: "jobs" as const,
    query: {
      state: outcome,
      ended_after: new Date(from).toISOString(),
      ended_before: new Date(from + HOUR).toISOString(),
    },
  };
}

function open(part: { seriesId?: string; dataIndex: number }): void {
  const outcome = OUTCOMES.find((name) => name === part.seriesId);
  if (outcome !== undefined) {
    void router.push(jobsOf(part.dataIndex, outcome));
  }
}

const memoryRows = computed<Cell[][]>(() =>
  quarters(minutes.value).map((quarter) => [
    { text: time(quarter.from) },
    { text: percent(quarter.memory) },
    { text: percent(quarter.pressure) },
    { text: count(quarter.stage) },
  ]),
);

const loadRows = computed<Cell[][]>(() =>
  quarters(minutes.value).map((quarter) => [
    { text: time(quarter.from) },
    { text: count(quarter.running) },
    { text: count(quarter.waiting) },
    { text: count(quarter.requests) },
  ]),
);

const hourRows = computed<Cell[][]>(() =>
  props.jobs.map((hour, index) => [
    { text: time(starts.value[index] ?? 0) },
    ...OUTCOMES.map((outcome) => ({
      text: format(hour[outcome]),
      ...(hour[outcome] > 0 ? { to: jobsOf(index, outcome) } : {}),
    })),
  ]),
);
</script>

<template>
  <section aria-labelledby="charts-title">
    <h2 id="charts-title" class="h5">
      {{ t("vue.charts.title") }}
    </h2>
    <p v-if="activity.data.value !== undefined && minutes.length === 0">
      {{ t("vue.charts.none") }}
    </p>
    <template v-else>
      <ChartFrame
        :title="t('vue.charts.memory_title')"
        :option="memory"
        group="last-day"
        :columns="[
          t('vue.charts.quarter'),
          t('vue.charts.memory_peak'),
          t('vue.charts.pressure_peak'),
          t('vue.charts.stage_column'),
        ]"
        :rows="memoryRows"
      />
      <ChartFrame
        :title="t('vue.charts.load_title')"
        :option="load"
        group="last-day"
        :columns="[
          t('vue.charts.quarter'),
          t('vue.charts.running_peak'),
          t('vue.charts.waiting_peak'),
          t('vue.charts.requests_sum'),
        ]"
        :rows="loadRows"
      />
    </template>
    <ChartFrame
      :title="t('vue.charts.jobs_title')"
      :option="ended"
      :columns="[t('vue.charts.hour'), ...OUTCOMES.map((outcome) => t(`vue.charts.${outcome}`))]"
      :rows="hourRows"
      @select="open"
    />
  </section>
</template>
