<script setup lang="ts">
// The workbench's section (UI-12). A job's output in LogView (block logview): every line as it came, ANSI colours on
// the tokens, stderr marked by a rule, long output virtual; display only, never a shell.
import { computed } from "vue";
import type { JobOutput } from "../api/generated";
import LogView from "./LogView.vue";
import { useTexts } from "../app/session";
import { demo } from "../workbench/demo";

const { t, language } = useTexts();
const ESC = "\u001b";
const lines = computed<JobOutput["lines"]>(() => {
  const faker = demo(language.value, 91);
  return Array.from({ length: 400 }, (_, index) => {
    const failed = index % 37 === 36;
    const colour = [32, 33, 34, 36][index % 4];
    return {
      id: index + 1,
      stream: failed ? "stderr" : "stdout",
      text: failed
        ? `${ESC}[31merror${ESC}[0m ${faker.hacker.phrase()}`
        : `${ESC}[${colour}m${faker.system.fileName()}${ESC}[0m ${faker.hacker.phrase()}`,
    };
  });
});
</script>

<template>
  <LogView :lines="lines" :label="t('vue.workbench.sample.output')" />
</template>
