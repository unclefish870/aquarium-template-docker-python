<script setup lang="ts">
// The metrics (LOG-13), for administrators: the Core Web Vitals the browsers measured of this interface, each with
// how often it was good, needed improvement or was poor, then the requests by URL pattern, the commits of SQLite and
// the tries lost against other writers, and what the caches waited for and refused, the most measured first. The same
// numbers as /metrics, summed over every process; polled.
import { Gauge } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { BAlert, BProgress, BProgressBar } from "bootstrap-vue-next";
import { computed } from "vue";
import { dirMetric, exportMetric, keys } from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import RollingText from "../../components/RollingText.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem } from "../feedback";
import { average, RATINGS, type Rating, rows, type Series, type Vital, vitals } from "../metrics";
import { usePolling } from "../polling";
import { useTexts } from "../session";
import { vScrollable } from "../../components/scrolling";

/** The most series one call may ask for (the API's largest page); far more than a program counts. */
const LIMIT = 1000;
const TONES: Record<Rating, "success" | "warning" | "danger"> = {
  good: "success",
  "needs-improvement": "warning",
  poor: "danger",
};

const { t, format } = useTexts();
const list = useQuery({
  key: keys.dirMetric({ limit: LIMIT }),
  query: ({ signal }) => dirMetric({ limit: LIMIT }, { signal }),
});
usePolling(list);
const series = computed(() => list.data.value?.series ?? []);
const measured = computed(() => vitals(series.value));
/** The tables below the web vitals, by the name of their heading. */
const tables = computed(() => [
  { name: "requests", found: rows(series.value, "request") },
  { name: "waits", found: rows(series.value, "sqlite_commit") },
  { name: "retries", found: rows(series.value, "sqlite_retry") },
  // aquarium:begin part rack-cache
  { name: "cache_waits", found: rows(series.value, "cache_wait") },
  { name: "cache_refused", found: rows(series.value, "cache_refused") },
  // aquarium:end part rack-cache
]);

/** A web vital as one reads it: the layout shift score to three places, the others in whole milliseconds. */
function value(name: Vital, number: number): string {
  return name === "CLS" ? format(Math.round(number * 1000) / 1000) : ms(Math.round(number));
}

function ms(number: number): string {
  return t("vue.metrics.ms", { value: format(Math.round(number * 10) / 10) });
}

const labels = (row: Series) =>
  Object.entries(row.labels)
    .map(([name, text]) => `${name}=${text}`)
    .join(" ");
</script>

<template>
  <PageHeader :title="t('vue.metrics.title')">
    <template #actions>
      <ExportButton :export="exportMetric" />
    </template>
  </PageHeader>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.metrics.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <template v-else>
    <section class="mb-4">
      <h2 class="h3">
        {{ t("vue.metrics.vitals") }}
      </h2>
      <p class="text-secondary">
        {{ t("vue.metrics.vitals_hint") }}
      </p>
      <div v-if="measured.length === 0" class="card">
        <EmptyState :icon="Gauge" :title="t('vue.metrics.no_vitals')" />
      </div>
      <ul v-else class="row row-deck row-cards list-unstyled">
        <li v-for="vital in measured" :key="vital.name" class="col-sm-6 col-lg-4">
          <div class="card">
            <div class="card-body">
              <div class="subheader">
                {{ t(`vue.metrics.names.${vital.name}`) }} ({{ vital.name }})
              </div>
              <div class="h1 mb-1 mt-2">
                {{ value(vital.name, vital.average) }}
              </div>
              <p class="text-secondary mb-2">
                <RollingText
                  text="vue.metrics.measured"
                  :params="{ count: vital.count, largest: value(vital.name, vital.largest) }"
                />
              </p>
              <BProgress :max="vital.count" class="mb-2" :aria-label="t('vue.metrics.ratings')">
                <template v-for="rating in RATINGS" :key="rating">
                  <BProgressBar
                    v-if="vital.ratings[rating] > 0"
                    :value="vital.ratings[rating]"
                    :variant="TONES[rating]"
                  />
                </template>
              </BProgress>
              <ul class="list-inline mb-0 small">
                <li v-for="rating in RATINGS" :key="rating" class="list-inline-item">
                  {{ t(`vue.metrics.rating.${rating}`, { count: vital.ratings[rating] }) }}
                </li>
              </ul>
            </div>
          </div>
        </li>
      </ul>
    </section>
    <section v-for="part in tables" :key="part.name" class="mb-4">
      <h2 class="h3">
        {{ t(`vue.metrics.${part.name}`) }}
      </h2>
      <div class="card">
        <EmptyState v-if="part.found.length === 0" :icon="Gauge" :title="t('metrics.none')" />
        <div v-else v-scrollable class="table-responsive">
          <table class="table card-table table-vcenter">
            <thead>
              <tr>
                <th scope="col">
                  {{ t("vue.metrics.series") }}
                </th>
                <th scope="col" class="text-end">
                  {{ t("vue.metrics.count") }}
                </th>
                <th scope="col" class="text-end">
                  {{ t("vue.metrics.average") }}
                </th>
                <th scope="col" class="text-end">
                  {{ t("vue.metrics.largest") }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in part.found" :key="labels(row)">
                <td>
                  <code>{{ labels(row) }}</code>
                </td>
                <td class="text-end">
                  {{ row.count }}
                </td>
                <td class="text-end">
                  {{ ms(average(row)) }}
                </td>
                <td class="text-end">
                  {{ ms(row.largest) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </template>
</template>
