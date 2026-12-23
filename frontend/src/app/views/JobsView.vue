<script setup lang="ts">
// The jobs (DAT-10), newest first and polled: their state, how far they are, and stop, continue or repeat where the
// account may. The filter is part of the address, so that the status page's chart leads here with the jobs of one
// hour and outcome, and a reload keeps it. Above the list, the jobs of the last day on the lanes
// of the slots in use at a time.
import { ListChecks } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { BAlert, BButton, BFormGroup, BFormSelect, BProgress } from "bootstrap-vue-next";
import { computed, defineAsyncComponent, ref, useId } from "vue";
import { useRoute, useRouter } from "vue-router";
import { type DirJobInput, exportJob } from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem } from "../feedback";
import { BADGE, type ShownState, progress, continuable, retryable, shownState, STATES, stoppable, useJobList, what } from "../jobs";
import { useJobActions } from "../job-actions";
import { sessionQuery, useTexts } from "../session";
import { vScrollable } from "../../components/scrolling";

const JobTimeline = defineAsyncComponent(() => import("../../charts/JobTimeline.vue"));

/** Jobs a page shows; "more" asks for that many more. */
const PAGE = 100;

const { t, format } = useTexts();
const id = useId();
const route = useRoute();
const router = useRouter();
const session = useQuery(sessionQuery);
const account = computed(() => session.data.value?.account);
const actions = useJobActions();
const limit = ref(PAGE);

const text = (name: string) => {
  const value = route.query[name];
  return typeof value === "string" && value !== "" ? value : undefined;
};
const state = computed(() => {
  const given = text("state");
  return STATES.includes(given as ShownState) ? (given as ShownState) : undefined;
});
const hour = computed(() => {
  const after = text("ended_after");
  const before = text("ended_before");
  return after !== undefined && before !== undefined ? { after, before } : undefined;
});
// What the list shows; the export takes every row of it, without paging.
const shown = computed<DirJobInput>(() => ({
  ...(state.value === undefined ? {} : { status: state.value }),
  ...(hour.value === undefined
    ? {}
    : { ended_after: hour.value.after, ended_before: hour.value.before }),
}));
const filter = computed<DirJobInput>(() => ({ limit: limit.value, ...shown.value }));
const list = useJobList(filter);
const jobs = computed(() => list.data.value?.jobs ?? []);

const options = computed(() => [
  { value: null, text: t("vue.jobs.every_state") },
  ...STATES.map((name) => ({ value: name, text: t(`jobs.state.${name}`) })),
]);

function choose(value: string | null): void {
  void router.replace({ query: { ...route.query, state: value ?? undefined } });
}

function forgetHour(): void {
  void router.replace({ query: { ...route.query, ended_after: undefined, ended_before: undefined } });
}
</script>

<template>
  <PageHeader :title="t('vue.jobs.title')">
    <template #actions>
      <ExportButton :export="exportJob" :input="shown" />
    </template>
  </PageHeader>
  <div class="card mb-4">
    <div class="card-body">
      <JobTimeline />
    </div>
  </div>
  <form class="row g-3 align-items-end mb-3" @submit.prevent>
    <BFormGroup :label="t('vue.jobs.state')" :label-for="`${id}-state`" class="col-sm-6 col-md-4">
      <BFormSelect
        :id="`${id}-state`"
        :model-value="state ?? null"
        :options="options"
        @update:model-value="choose($event as string | null)"
      />
    </BFormGroup>
  </form>
  <BAlert
    v-if="hour"
    :model-value="true"
    variant="info"
    class="d-flex flex-wrap align-items-center gap-3"
  >
    {{ t("vue.jobs.ended_between", { from: format(new Date(hour.after)), to: format(new Date(hour.before)) }) }}
    <BButton size="sm" variant="outline-primary" @click="forgetHour">
      {{ t("vue.jobs.every_hour") }}
    </BButton>
  </BAlert>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.jobs.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <div v-else class="card">
    <EmptyState v-if="jobs.length === 0" :icon="ListChecks" :title="t('vue.jobs.none')" />
    <div v-else v-scrollable class="table-responsive">
      <table class="table card-table table-vcenter">
        <thead>
          <tr>
            <th scope="col">
              {{ t("vue.jobs.job") }}
            </th>
            <th scope="col">
              {{ t("vue.jobs.state") }}
            </th>
            <th scope="col">
              {{ t("vue.jobs.progress_column") }}
            </th>
            <th scope="col">
              {{ t("vue.jobs.created") }}
            </th>
            <th scope="col">
              {{ t("vue.jobs.account") }}
            </th>
            <th scope="col">
              <span class="visually-hidden">{{ t("vue.jobs.actions") }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="job in jobs" :key="job.id">
            <td>
              <RouterLink :to="{ name: 'job', params: { job: job.id } }">
                {{ t("vue.jobs.title_of", { job: job.id, what: what(job) }) }}
              </RouterLink>
            </td>
            <td>
              <StatusBadge
                :tone="BADGE[shownState(job)]"
                :label="t(`jobs.state.${shownState(job)}`)"
                dot
                :pulse="job.state === 'running'"
              />
            </td>
            <td>
              <BProgress
                v-if="progress(job)"
                :value="progress(job)?.handled"
                :max="progress(job)?.total"
                class="progress-sm"
                :aria-label="t('vue.jobs.progress', { handled: progress(job)?.handled ?? 0, total: progress(job)?.total ?? 0 })"
              />
            </td>
            <td>{{ format(new Date(job.created)) }}</td>
            <td>{{ job.actor ?? t("vue.jobs.terminal") }}</td>
            <td>
              <div v-if="account" class="btn-list flex-nowrap justify-content-end">
                <BButton
                  v-if="stoppable(job, account)"
                  size="sm"
                  variant="outline-danger"
                  :disabled="actions.busy.value"
                  @click="actions.stop(job.id)"
                >
                  {{ t("vue.jobs.stop") }}
                </BButton>
                <BButton
                  v-if="continuable(job, account)"
                  size="sm"
                  variant="outline-primary"
                  :disabled="actions.busy.value"
                  @click="actions.cont(job.id)"
                >
                  {{ t("vue.jobs.cont") }}
                </BButton>
                <BButton
                  v-if="retryable(job, account)"
                  size="sm"
                  variant="outline-primary"
                  :disabled="actions.busy.value"
                  @click="actions.retry(job.id)"
                >
                  {{ t("vue.jobs.retry") }}
                </BButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="list.data.value?.next" class="card-footer">
      <BButton variant="outline-secondary" @click="limit += PAGE">
        {{ t("vue.jobs.more") }}
      </BButton>
    </div>
  </div>
</template>
