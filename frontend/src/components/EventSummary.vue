<script setup lang="ts">
// The polled events by level and the newest one; a new event shows without a reload (UI-02).
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed } from "vue";
import { countLevels, useEvents } from "../app/events";
import { problem } from "../app/feedback";
import { useTexts } from "../app/session";
import SkeletonLines from "./SkeletonLines.vue";

const { t, format } = useTexts();
const events = useEvents();
const entries = computed(() => events.data.value?.entries ?? []);
const counts = computed(() => [...countLevels(entries.value)]);
const newest = computed(() => entries.value[0]);
</script>

<template>
  <section :aria-busy="events.isPending.value">
    <h2 class="h5">
      {{ t("vue.app.by_level") }}
    </h2>
    <BAlert v-if="events.error.value !== null" :model-value="true" variant="danger">
      {{ t("vue.events.failed") }} {{ problem(events.error.value, t) }}
      <BButton variant="link" class="p-0 align-baseline" @click="events.refetch()">
        {{ t("vue.app.reload") }}
      </BButton>
    </BAlert>
    <SkeletonLines v-if="events.isPending.value" :widths="[4, 3]" />
    <p v-else-if="newest === undefined">
      {{ t("web.status.no_events") }}
    </p>
    <template v-else>
      <ul v-auto-animate>
        <li v-for="[level, count] in counts" :key="level">
          {{ t("vue.app.count", { level, count }) }}
        </li>
      </ul>
      <h2 class="h5">
        {{ t("vue.app.newest") }}
      </h2>
      <p>
        {{ format(newest.at) }}, {{ newest.level }}: <code>{{ newest.event }}</code>
      </p>
    </template>
  </section>
</template>
