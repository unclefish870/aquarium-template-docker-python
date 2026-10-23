<script setup lang="ts">
// Filters the events by text and level without a server round trip; the counts, the summary and the table
// follow every keystroke (V1).
import { computed, ref, useId } from "vue";
import { countLevels, type EventEntry } from "../events";
import { type Texts, text } from "../texts";

const props = defineProps<{ events: readonly EventEntry[]; texts: Texts }>();

const id = useId();
const query = ref("");
const hidden = ref(new Set<string>());

const levels = computed(() => [...countLevels(props.events)]);
const shown = computed(() => {
  const words = query.value.trim().toLowerCase();
  return props.events.filter(
    (entry) =>
      !hidden.value.has(entry.level) &&
      [entry.event, entry.error_id ?? "", ...entry.details].join(" ").toLowerCase().includes(words),
  );
});

function toggle(level: string): void {
  const next = new Set(hidden.value);
  if (!next.delete(level)) {
    next.add(level);
  }
  hidden.value = next;
}

function t(key: string, params?: Record<string, string | number>): string {
  return text(props.texts, key, params);
}
</script>

<template>
  <p v-if="events.length === 0">
    {{ t("web.status.no_events") }}
  </p>
  <template v-else>
    <form role="search" @submit.prevent>
      <label :for="`${id}-search`">{{ t("vue.events.search") }}</label>
      <input :id="`${id}-search`" v-model="query" type="search">
      <fieldset>
        <legend>{{ t("vue.events.levels") }}</legend>
        <div class="choices">
          <span v-for="[level, count] in levels" :key="level">
            <input
              :id="`${id}-${level}`"
              type="checkbox"
              :checked="!hidden.has(level)"
              @change="toggle(level)"
            >
            <label :for="`${id}-${level}`">{{ level }} ({{ count }})</label>
          </span>
        </div>
      </fieldset>
    </form>
    <p role="status">
      {{ t("vue.events.shown", { shown: shown.length, total: events.length }) }}
    </p>
    <table v-if="shown.length > 0">
      <thead>
        <tr>
          <th scope="col">
            {{ t("web.status.time") }}
          </th>
          <th scope="col">
            {{ t("web.status.level") }}
          </th>
          <th scope="col">
            {{ t("web.status.event") }}
          </th>
          <th scope="col">
            {{ t("web.status.error_id") }}
          </th>
          <th scope="col">
            {{ t("web.status.details") }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(entry, index) in shown" :key="index" :class="entry.level">
          <td>{{ entry.time }}</td>
          <td>{{ entry.level }}</td>
          <td><code>{{ entry.event }}</code></td>
          <td>{{ entry.error_id ?? "" }}</td>
          <td>
            <template v-for="detail in entry.details" :key="detail">
              <code>{{ detail }}</code>{{ " " }}
            </template>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else>
      {{ t("vue.events.none_match") }}
    </p>
  </template>
</template>
