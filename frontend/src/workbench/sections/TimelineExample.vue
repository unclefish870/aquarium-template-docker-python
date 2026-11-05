<script setup lang="ts">
// What happened, newest first (STK-02): a title, its time, a detail, and an icon in a tone.
import { CircleCheck, CircleX, Play } from "@lucide/vue";
import { computed } from "vue";
import TimelineList, { type TimelineEntry } from "../../components/TimelineList.vue";
import { useTexts } from "../../app/session";
import { demo } from "../demo";

const { t, language } = useTexts();
const entries = computed<TimelineEntry[]>(() => {
  const faker = demo(language.value, 21);
  const times = Array.from({ length: 3 }, () => faker.date.recent({ days: 2 }).toISOString()).sort().reverse();
  return [
    { key: 1, title: t("vue.workbench.sample.finished"), time: times[0] ?? "", detail: faker.system.fileName(), icon: CircleCheck, tone: "success" },
    { key: 2, title: t("vue.workbench.sample.failed"), time: times[1] ?? "", detail: faker.hacker.phrase(), icon: CircleX, tone: "danger" },
    { key: 3, title: t("vue.workbench.sample.started"), time: times[2] ?? "", icon: Play, tone: "info" },
  ];
});
</script>

<template>
  <TimelineList :entries="entries" />
</template>
