<script setup lang="ts">
// The events by level and the newest one, from the shared store.
import { computed, inject } from "vue";
import { text } from "../../texts";
import { TEXTS } from "../context";
import { useEventsStore } from "../store";

const texts = inject(TEXTS, {});
const store = useEventsStore();
const newest = computed(() => store.events[0]);

function t(key: string, params?: Record<string, string | number>): string {
  return text(texts, key, params);
}
</script>

<template>
  <h2>{{ t("vue.app.overview") }}</h2>
  <p v-if="newest === undefined">
    {{ t("web.status.no_events") }}
  </p>
  <template v-else>
    <h3>{{ t("vue.app.by_level") }}</h3>
    <ul>
      <li v-for="[level, count] in store.counts" :key="level">
        {{ t("vue.app.count", { level, count }) }}
      </li>
    </ul>
    <h3>{{ t("vue.app.newest") }}</h3>
    <p>
      {{ newest.time }}, {{ newest.level }}: <code>{{ newest.event }}</code>
    </p>
  </template>
  <button type="button" class="quiet" @click="store.load()">
    {{ t("vue.app.reload") }}
  </button>
</template>
