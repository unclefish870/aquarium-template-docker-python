<script setup lang="ts">
// The polled events with their filter; administrators only, as the API.
import { BAlert } from "bootstrap-vue-next";
import { computed } from "vue";
import EventFilter from "../../components/EventFilter.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import { useEvents } from "../events";
import { problem } from "../feedback";
import { useTexts } from "../session";

const { t } = useTexts();
const events = useEvents();
const entries = computed(() => events.data.value?.entries ?? []);
</script>

<template>
  <h1 class="h3">
    {{ t("vue.app.events") }}
  </h1>
  <BAlert v-if="events.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.events.failed") }} {{ problem(events.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="events.isPending.value" :widths="[6, 4, 8, 5]" />
  <EventFilter v-else :events="entries" />
</template>
