<script setup lang="ts">
// Filters the events by text and level without a server round trip; the counts, the summary and the table
// follow every keystroke, the rows move with AutoAnimate (still with reduced motion).
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import { BFormCheckbox, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import { countLevels, type EventEntry } from "../app/events";
import { useTexts } from "../app/session";

const props = defineProps<{ events: readonly EventEntry[] }>();

const { t, format } = useTexts();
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
</script>

<template>
  <p v-if="events.length === 0">
    {{ t("web.status.no_events") }}
  </p>
  <template v-else>
    <form role="search" @submit.prevent>
      <BFormGroup :label="t('vue.events.search')" :label-for="`${id}-search`">
        <BFormInput :id="`${id}-search`" v-model="query" type="search" />
      </BFormGroup>
      <fieldset class="mb-3">
        <legend class="form-label">
          {{ t("vue.events.levels") }}
        </legend>
        <BFormCheckbox
          v-for="[level, count] in levels"
          :id="`${id}-${level}`"
          :key="level"
          :model-value="!hidden.has(level)"
          inline
          @update:model-value="toggle(level)"
        >
          {{ level }} ({{ count }})
        </BFormCheckbox>
      </fieldset>
    </form>
    <p role="status">
      {{ t("vue.events.shown", { shown: shown.length, total: events.length }) }}
    </p>
    <table v-if="shown.length > 0" class="table">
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
      <tbody v-auto-animate>
        <tr v-for="entry in shown" :key="entry.id" :class="entry.level">
          <td>{{ format(entry.at) }}</td>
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
