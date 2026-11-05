<script setup lang="ts">
// A figure that changes rolls to its new value (Number-Flow): in a StatCard, and the numbers of a sentence with
// RollingText; still with reduced motion.
import { BButton } from "bootstrap-vue-next";
import { ref } from "vue";
import RollingText from "../../components/RollingText.vue";
import StatCard from "../../components/StatCard.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const count = ref(42);
</script>

<template>
  <div class="vstack gap-2">
    <StatCard :label="t('vue.workbench.sample.jobs')" :value="count" />
    <p class="mb-0">
      <RollingText text="vue.workbench.sample.waiting" :params="{ count }" />
    </p>
    <div>
      <BButton variant="outline-secondary" size="sm" @click="count += 17">
        {{ t("vue.workbench.sample.more") }}
      </BButton>
    </div>
  </div>
</template>
