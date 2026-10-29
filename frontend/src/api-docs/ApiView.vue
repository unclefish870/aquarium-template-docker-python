<script setup lang="ts">
// The administration page "API" (block api-docs, UI-18): the reference of the program's API, read from the
// OpenAPI document, with a note in the interface's language that the reference itself is English.
import { useQuery } from "@pinia/colada";
import { BAlert, BPlaceholder } from "bootstrap-vue-next";
import { computed } from "vue";
import { keys, openapi } from "../api/generated";
import { problem } from "../app/feedback";
import { sessionQuery, useTexts } from "../app/session";
import ApiReference from "./ApiReference.vue";

const { t } = useTexts();
const session = useQuery(sessionQuery);
const spec = useQuery({ key: keys.openapi(), query: () => openapi() });
const development = computed(() => session.data.value?.development === true);
</script>

<template>
  <h1 class="h3">
    {{ t("vue.api.title") }}
  </h1>
  <p>{{ t("vue.api.note") }}</p>
  <BAlert v-if="spec.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.api.failed") }} {{ problem(spec.error.value, t) }}
  </BAlert>
  <p v-else-if="spec.data.value === undefined" class="placeholder-glow" aria-busy="true">
    <span class="visually-hidden">{{ t("vue.api.loading") }}</span>
    <BPlaceholder cols="8" />
    <BPlaceholder cols="5" />
  </p>
  <ApiReference v-else :spec="spec.data.value" :development="development" />
</template>
