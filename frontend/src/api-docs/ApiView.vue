<script setup lang="ts">
// The administration page "API" (block api-docs, UI-18): the reference of the program's API, read from the
// OpenAPI document, with a note in the interface's language that the reference itself is English.
import { inject, onMounted, ref } from "vue";
import { openapi } from "../api/generated";
import { DEVELOPMENT, TEXTS } from "../app/context";
import { text } from "../texts";
import ApiReference from "./ApiReference.vue";

const texts = inject(TEXTS, {});
const development = inject(DEVELOPMENT, false);
const spec = ref<Record<string, unknown> | null>(null);
const failed = ref(false);

onMounted(async () => {
  try {
    spec.value = await openapi();
  } catch {
    failed.value = true;
  }
});
</script>

<template>
  <h2>{{ text(texts, "vue.api.title") }}</h2>
  <p class="note">
    {{ text(texts, "vue.api.note") }}
  </p>
  <p v-if="failed" class="message error" role="alert">
    {{ text(texts, "vue.api.failed") }}
  </p>
  <p v-else-if="spec === null">
    {{ text(texts, "vue.api.loading") }}
  </p>
  <ApiReference v-else :spec="spec" :development="development" />
</template>
