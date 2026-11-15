<script setup lang="ts">
// The wrapper of Swagger UI (block external-access, UI-18): the only component whose content is not Vue's. Swagger UI
// brings React and renders the reference into the element below; Vue only hands it the document.
import { onMounted, onUnmounted, useTemplateRef } from "vue";
import { renderReference } from "./swagger";

const props = defineProps<{ spec: Record<string, unknown>; development: boolean }>();
const root = useTemplateRef<HTMLElement>("root");

let watcher: MutationObserver | undefined;
let gone = false;

onMounted(async () => {
  if (root.value !== null) {
    watcher = await renderReference(root.value, props.spec, props.development);
    if (gone) {
      watcher.disconnect();
    }
  }
});

onUnmounted(() => {
  gone = true;
  watcher?.disconnect();
});
</script>

<template>
  <!-- Swagger UI's own labels are English (UI-18), and screen readers read them so. -->
  <div ref="root" class="api-reference" lang="en" />
</template>
