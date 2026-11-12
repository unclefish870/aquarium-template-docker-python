<script setup lang="ts">
// Filters the events by text and level without a server round trip; the counts, the summary and the table
// follow every keystroke, the rows move with AutoAnimate and the counts roll with Number-Flow (both still with reduced
// motion). Each level is a badge in its
// colour; an empty list or filter shows an empty state.
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import NumberFlow from "@number-flow/vue";
import { ScrollText, SearchX } from "@lucide/vue";
import { BFormCheckbox, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import { countLevels, type EventEntry, levelTone } from "../app/events";
import { useTexts } from "../texts";
import EmptyState from "./EmptyState.vue";
import StatusBadge from "./StatusBadge.vue";
import { vScrollable } from "./scrolling";

const props = defineProps<{ events: readonly EventEntry[] }>();

const { t, format, language } = useTexts();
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
  <div class="card">
    <EmptyState v-if="events.length === 0" :icon="ScrollText" :title="t('web.status.no_events')" />
    <template v-else>
      <form role="search" class="card-body" @submit.prevent>
        <BFormGroup :label="t('vue.events.search')" :label-for="`${id}-search`" class="mb-3">
          <BFormInput :id="`${id}-search`" v-model="query" type="search" />
        </BFormGroup>
        <fieldset>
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
            {{ level }} (<NumberFlow :value="count" :locales="language" />)
          </BFormCheckbox>
        </fieldset>
      </form>
      <div class="card-body">
        <p role="status" class="mb-0 text-secondary">
          {{ t("vue.events.shown", { shown: shown.length, total: events.length }) }}
        </p>
      </div>
      <div v-if="shown.length > 0" v-scrollable class="table-responsive">
        <table class="table card-table table-vcenter">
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
            <tr v-for="entry in shown" :key="entry.id">
              <td>{{ format(entry.at) }}</td>
              <td>
                <StatusBadge :tone="levelTone(entry.level)" :label="entry.level" />
              </td>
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
      </div>
      <EmptyState v-else :icon="SearchX" :title="t('vue.events.none_match')" />
    </template>
  </div>
</template>
