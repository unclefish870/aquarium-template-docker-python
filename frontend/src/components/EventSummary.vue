<script setup lang="ts">
// The polled events by level and the newest one, as a card on the status page; a new event shows without a reload
// (UI-02). Each level is a badge in its colour with the count in words.
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import { ScrollText } from "@lucide/vue";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed } from "vue";
import { countLevels, levelTone, useEvents } from "../app/events";
import { problem } from "../app/feedback";
import { useTexts } from "../texts";
import EmptyState from "./EmptyState.vue";
import SkeletonLines from "./SkeletonLines.vue";
import StatusBadge from "./StatusBadge.vue";
import TimelineList from "./TimelineList.vue";

const { t } = useTexts();
const events = useEvents();
const entries = computed(() => events.data.value?.entries ?? []);
const counts = computed(() => [...countLevels(entries.value)]);
const newest = computed(() => entries.value[0]);
</script>

<template>
  <section class="card" aria-labelledby="events-title" :aria-busy="events.isPending.value">
    <div class="card-header">
      <h2 id="events-title" class="card-title">
        {{ t("vue.app.by_level") }}
      </h2>
      <div class="card-actions">
        <RouterLink :to="{ name: 'events' }">
          {{ t("vue.events.all") }}
        </RouterLink>
      </div>
    </div>
    <div v-if="events.error.value !== null" class="card-body">
      <BAlert :model-value="true" variant="danger" class="mb-0">
        {{ t("vue.events.failed") }} {{ problem(events.error.value, t) }}
        <BButton variant="link" class="p-0 align-baseline" @click="events.refetch()">
          {{ t("vue.app.reload") }}
        </BButton>
      </BAlert>
    </div>
    <div v-if="events.isPending.value" class="card-body">
      <SkeletonLines :widths="[4, 3]" />
    </div>
    <EmptyState v-else-if="newest === undefined" :icon="ScrollText" :title="t('web.status.no_events')" />
    <div v-else class="card-body">
      <ul v-auto-animate class="badge-list list-unstyled">
        <li v-for="[level, count] in counts" :key="level">
          <StatusBadge :tone="levelTone(level)" :label="t('vue.app.count', { level, count })" />
        </li>
      </ul>
      <h3 class="h4 mt-3">
        {{ t("vue.app.newest") }}
      </h3>
      <TimelineList
        :entries="[{ key: newest.id, title: newest.event, time: newest.at.toISOString(), detail: newest.level }]"
        simple
      />
    </div>
  </section>
</template>
