<script setup lang="ts">
// What changes, before a change or in the audit (STK-02): DiffView for a text or code, side by side where the screen
// is wide; WordDiff for a short value, word by word, such as the timing of a schedule.
import DiffView from "../../components/DiffView.vue";
import WordDiff from "../../components/WordDiff.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const before = "jobs:\n  keep_days: 30\n  parallel: 2\nbackup:\n  keep: 7\n";
const after = "jobs:\n  keep_days: 14\n  parallel: 2\nbackup:\n  keep: 7\n  verify: true\n";
</script>

<template>
  <div class="vstack gap-3">
    <DiffView
      :before="before"
      :after="after"
      language="yaml"
      layout="split"
    />
    <p class="mb-0">
      {{ t("vue.workbench.sample.schedule") }}:
      <WordDiff before="0 3 * * *" after="30 4 * * 1-5" />
    </p>
    <p class="mb-0">
      {{ t("vue.workbench.sample.name") }}:
      <WordDiff before="nightly backup of the archive" after="weekly backup of the photo archive" />
    </p>
  </div>
</template>
