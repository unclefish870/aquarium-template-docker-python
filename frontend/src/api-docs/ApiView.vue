<script setup lang="ts">
// The administration page "API" (block external-access, UI-18): the reference of the program's API, read from the
// OpenAPI document, with a note in the interface's language that the reference itself is English.
import { useQuery } from "@pinia/colada";
import { BAlert } from "bootstrap-vue-next";
import { computed } from "vue";
import { keys, openapi } from "../api/generated";
import { problem } from "../app/feedback";
import PageHeader from "../app/frame/PageHeader.vue";
import { sessionQuery, useTexts } from "../app/session";
import SkeletonLines from "../components/SkeletonLines.vue";
import ApiReference from "./ApiReference.vue";

const { t } = useTexts();
const session = useQuery(sessionQuery);
const spec = useQuery({ key: keys.openapi(), query: () => openapi() });
const development = computed(() => session.data.value?.development === true);
</script>

<template>
  <PageHeader :title="t('vue.api.title')" />
  <p>{{ t("vue.api.note") }}</p>
  <BAlert v-if="spec.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.api.failed") }} {{ problem(spec.error.value, t) }}
  </BAlert>
  <SkeletonLines v-else-if="spec.data.value === undefined" :widths="[8, 5]" />
  <ApiReference v-else :spec="spec.data.value" :development="development" />
</template>
