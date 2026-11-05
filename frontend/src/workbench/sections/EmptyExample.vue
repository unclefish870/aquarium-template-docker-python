<script setup lang="ts">
// An empty list says why it is empty and offers the next step (STK-02), instead of an empty table.
import { Inbox, Plus } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import EmptyState from "../../components/EmptyState.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <EmptyState :title="t('vue.workbench.sample.empty')" :subtitle="t('vue.workbench.sample.empty_hint')" :icon="Inbox">
    <template #action>
      <BButton variant="primary">
        <Plus class="icon" aria-hidden="true" />
        {{ t("vue.workbench.sample.add") }}
      </BButton>
    </template>
  </EmptyState>
</template>
