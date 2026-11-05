<script setup lang="ts">
// Steps of a process that runs in order (STK-02): the current one marked, the done ones said for screen readers too.
import { computed } from "vue";
import StepsBar from "../../components/StepsBar.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const steps = computed(() => [1, 2, 3].map((number) => t("vue.workbench.sample.step", { number })));
</script>

<template>
  <div class="vstack gap-3">
    <StepsBar
      :steps="steps"
      :current="1"
      :label="t('vue.workbench.sample.steps')"
      numbered
    />
    <StepsBar
      :steps="steps"
      :current="2"
      :label="t('vue.workbench.sample.steps')"
      vertical
    />
  </div>
</template>
