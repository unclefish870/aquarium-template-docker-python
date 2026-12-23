<script setup lang="ts">
// One job (DAT-10): what it runs, its state and times, what its process uses (UI-13), its arguments, why it failed, its
// failed items and its earlier attempts as a timeline, the question of one that waits for an approval, stop, continue or repeat where the account may, and what its
// process wrote, polled while it runs. The output is only for the job's account and administrators; others see the job without it.
import { RotateCcw } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { BAlert, BButton, BProgress } from "bootstrap-vue-next";
import { computed } from "vue";
import { useRoute } from "vue-router";
import { keys, typeJob } from "../../api/generated";
import KeyValueGrid, { type KeyValue } from "../../components/KeyValueGrid.vue";
import RollingText from "../../components/RollingText.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import TimelineList, { type TimelineEntry } from "../../components/TimelineList.vue";
import PageHeader from "../frame/PageHeader.vue";
import JobApproval from "../JobApproval.vue";
import { problem } from "../feedback";
import { BADGE, load, messageParams, progress, continuable, retryable, shownState, stoppable, what } from "../jobs";
import { useJobActions } from "../job-actions";
import { usePolling } from "../polling";
import { sessionQuery, useTexts } from "../session";
import { ApiError } from "../../api/http";
import LogView from "../../logview/LogView.vue";
import { useJobOutput } from "../../logview/output";

const { t, format } = useTexts();
const route = useRoute("job");
const number = computed(() => Number(route.params.job));
const session = useQuery(sessionQuery);
const account = computed(() => session.data.value?.account);
const actions = useJobActions();

const details = useQuery({
  key: computed(() => keys.typeJob({ job: number.value })),
  query: ({ signal }) => typeJob({ job: number.value }, { signal }),
});
usePolling(details);
const job = computed(() => details.data.value?.job);
const step = computed(() => (job.value ? progress(job.value) : null));
const usage = computed(() => (job.value ? load(job.value) : null));
const error = computed(() => details.data.value?.error ?? null);

// The facts of the job; state and schedule are drawn by the grid's slot, as a badge and a link.
const facts = computed<KeyValue[]>(() => {
  const shown = job.value;
  if (shown === undefined) {
    return [];
  }
  return [
    { key: "state", label: t("vue.jobs.state") },
    { key: "created", label: t("vue.jobs.created"), value: format(new Date(shown.created)) },
    { key: "updated", label: t("vue.jobs.updated"), value: format(new Date(shown.updated)) },
    { key: "account", label: t("vue.jobs.account"), value: shown.actor ?? t("vue.jobs.terminal") },
    ...(shown.schedule ? [{ key: "schedule", label: t("vue.jobs.schedule"), value: shown.schedule }] : []),
    ...(shown.exit_code === null ? [] : [{ key: "exit_code", label: t("vue.jobs.exit_code"), value: shown.exit_code }]),
    ...Object.entries(details.data.value?.arguments ?? {}).map(([name, value]) => ({
      key: `argument-${name}`,
      label: name,
      value: String(value),
    })),
  ];
});

const attempts = computed<TimelineEntry[]>(() =>
  (details.data.value?.attempts ?? []).map((attempt) => ({
    key: attempt.attempt,
    title: t("vue.jobs.attempt", { attempt: attempt.attempt }),
    time: attempt.ended,
    detail: t(`error.${attempt.failure.key}`, messageParams(attempt.failure.params)),
    icon: RotateCcw,
    tone: "danger",
  })),
);
const output = useJobOutput(number);
const hidden = computed(() => output.error.value instanceof ApiError && output.error.value.status === 403);
</script>

<template>
  <BAlert v-if="details.error.value !== null" :model-value="true" variant="danger">
    {{ problem(details.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="details.isPending.value" :widths="[6, 8, 5]" />
  <template v-else-if="job">
    <PageHeader :title="t('vue.jobs.title_of', { job: job.id, what: what(job) })" :pretitle="t('vue.jobs.one')">
      <template v-if="account" #actions>
        <BButton
          v-if="stoppable(job, account)"
          variant="outline-danger"
          :disabled="actions.busy.value"
          @click="actions.stop(job.id)"
        >
          {{ t("vue.jobs.stop") }}
        </BButton>
        <BButton
          v-if="continuable(job, account)"
          variant="outline-primary"
          :disabled="actions.busy.value"
          @click="actions.cont(job.id)"
        >
          {{ t("vue.jobs.cont") }}
        </BButton>
        <BButton
          v-if="retryable(job, account)"
          variant="outline-primary"
          :disabled="actions.busy.value"
          @click="actions.retry(job.id)"
        >
          {{ t("vue.jobs.retry") }}
        </BButton>
      </template>
    </PageHeader>
    <section v-if="job.approval" class="card mb-3" aria-labelledby="approval-title">
      <div class="card-header">
        <h2 id="approval-title" class="card-title">
          {{ t("vue.jobs.asks") }}
        </h2>
      </div>
      <div class="card-body">
        <JobApproval :job="job" :account="account" />
      </div>
    </section>
    <section class="card mb-3" aria-labelledby="details-title">
      <div class="card-header">
        <h2 id="details-title" class="card-title">
          {{ t("vue.jobs.details") }}
        </h2>
      </div>
      <div class="card-body">
        <KeyValueGrid :items="facts">
          <template #value="{ item }">
            <StatusBadge
              v-if="item.key === 'state'"
              :tone="BADGE[shownState(job)]"
              :label="t(`jobs.state.${shownState(job)}`)"
              dot
              :pulse="job.state === 'running'"
            />
            <RouterLink v-else-if="item.key === 'schedule'" :to="{ name: 'schedules' }">
              {{ item.value }}
            </RouterLink>
            <template v-else>
              {{ item.value }}
            </template>
          </template>
        </KeyValueGrid>
        <template v-if="step">
          <BProgress
            :value="step.handled"
            :max="step.total"
            class="progress-sm mt-3"
            :aria-label="t('vue.jobs.progress', { handled: step.handled, total: step.total })"
          />
          <p class="text-secondary mt-1 mb-0">
            <RollingText text="jobs.counts" :params="{ ...job.counts }" />
          </p>
        </template>
        <p v-if="usage" class="text-secondary mt-2 mb-0">
          <RollingText :text="usage.text" :params="usage.params" />
        </p>
      </div>
    </section>
    <BAlert v-if="error" :model-value="true" variant="danger">
      {{ t(`error.${error.key}`, messageParams(error.params)) }}
      <template v-if="error.error_id">
        ({{ t("error.id", { error_id: error.error_id }) }})
      </template>
    </BAlert>
    <section v-if="(details.data.value?.failures.length ?? 0) > 0" class="card mb-3" aria-labelledby="failures-title">
      <div class="card-header">
        <h2 id="failures-title" class="card-title">
          {{ t("vue.jobs.failures") }}
        </h2>
      </div>
      <ul class="list-group list-group-flush">
        <li v-for="failure in details.data.value?.failures" :key="failure.item" class="list-group-item">
          <code>{{ failure.item }}</code>: {{ t(`error.${failure.error}`, messageParams(failure.params)) }}
          <template v-if="failure.error_id">
            ({{ t("error.id", { error_id: failure.error_id }) }})
          </template>
        </li>
      </ul>
    </section>
    <section v-if="attempts.length > 0" class="mb-3" aria-labelledby="attempts-title">
      <h2 id="attempts-title" class="h3">
        {{ t("vue.jobs.attempts") }}
      </h2>
      <TimelineList :entries="attempts" />
    </section>
    <section aria-labelledby="output-title" class="card">
      <div class="card-header">
        <h2 id="output-title" class="card-title">
          {{ t("vue.jobs.output") }}
        </h2>
      </div>
      <div class="card-body">
        <p v-if="hidden">
          {{ t("vue.jobs.output_hidden") }}
        </p>
        <BAlert v-else-if="output.error.value !== null" :model-value="true" variant="danger">
          {{ problem(output.error.value, t) }}
        </BAlert>
        <SkeletonLines v-else-if="output.isPending.value" :widths="[8, 7, 8]" />
        <template v-else-if="output.data.value">
          <p v-if="output.data.value.removed">
            {{ t("jobs.output_removed") }}
          </p>
          <template v-else>
            <p v-if="output.data.value.dropped > 0">
              {{ t("jobs.output_dropped", { count: output.data.value.dropped }) }}
            </p>
            <p v-if="output.data.value.lines.length === 0">
              {{ t("jobs.output_none") }}
            </p>
            <LogView v-else :lines="output.data.value.lines" :label="t('vue.jobs.output')" />
          </template>
        </template>
      </div>
    </section>
  </template>
</template>
