<script setup lang="ts">
// The workbench's section (UI-12). The installable app (block installable-app): only in a secure context a service
// worker keeps the app's shell; the notice "new version" offers the reload and never reloads by itself.
import { BButton } from "bootstrap-vue-next";
import { computed, onMounted, ref } from "vue";
import KeyValueGrid, { type KeyValue } from "../components/KeyValueGrid.vue";
import { useUpdates } from "../app/updates";
import { useTexts } from "../app/session";

const { t } = useTexts();
const updates = useUpdates();
const worker = ref<string>("");

onMounted(async () => {
  const registration = await navigator.serviceWorker?.getRegistration();
  const state = registration?.active?.state ?? registration?.installing?.state;
  worker.value = state ?? t("vue.workbench.sample.none");
});

const facts = computed<KeyValue[]>(() => [
  { key: "secure", label: t("vue.workbench.sample.secure"), value: t(window.isSecureContext ? "vue.workbench.sample.yes" : "vue.workbench.sample.no") },
  { key: "worker", label: t("vue.workbench.sample.worker"), value: worker.value },
  { key: "update", label: t("vue.workbench.sample.update"), value: t(updates.available ? "vue.workbench.sample.yes" : "vue.workbench.sample.no") },
]);
</script>

<template>
  <div class="vstack gap-2">
    <KeyValueGrid :items="facts" horizontal />
    <div>
      <BButton
        variant="outline-secondary"
        size="sm"
        :disabled="updates.available"
        @click="updates.offer()"
      >
        {{ t("vue.workbench.sample.offer") }}
      </BButton>
    </div>
  </div>
</template>
