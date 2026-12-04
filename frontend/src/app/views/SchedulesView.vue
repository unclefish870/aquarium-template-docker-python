<script setup lang="ts">
// The schedules (DAT-16): their runs of the next seven days as a week view, then when each runs,
// in words, its command line, the next time and the last run, and for its owner and administrators: hold and unhold
// (the message offers to switch back), run now, change and delete. Changes send the version they were read at; one made
// meanwhile elsewhere is a 412 with "changed in the meantime" (UI-08). Polled, so that a run shows.
import { CalendarClock } from "@lucide/vue";
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton, BFormCheckbox } from "bootstrap-vue-next";
import { computed, defineAsyncComponent, ref } from "vue";
import {
  commands,
  delSchedule,
  dirSchedule,
  exportSchedule,
  holdSchedule,
  keys,
  runSchedule,
  type ScheduleReport,
  unholdSchedule,
} from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import ScheduleForm from "../../components/ScheduleForm.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { BADGE, type JobState } from "../jobs";
import { readAgain, usePolling } from "../polling";
import { type Schedule, timingText } from "../schedules";
import { sessionQuery, useTexts } from "../session";

const SchedulePreview = defineAsyncComponent(() => import("../../charts/SchedulePreview.vue"));

const { t, format } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const account = computed(() => session.data.value?.account);
const list = useQuery({
  key: keys.dirSchedule(),
  query: ({ signal }) => dirSchedule({}, { signal }),
});
usePolling(list);
const schedules = computed(() => list.data.value?.schedules ?? []);
/** The form that is open: a new schedule, one to change, or none. */
const editing = ref<Schedule | "new" | null>(null);
const busy = ref(false);

function mine(schedule: Schedule): boolean {
  return account.value?.admin === true || schedule.owner === account.value?.name;
}

/** Who made a schedule: the program preset it, it came from the terminal, or an account made it. */
function madeBy(schedule: Schedule): string {
  if (schedule.preset) {
    return t("vue.schedules.preset");
  }
  return schedule.owner === null ? t("vue.schedules.terminal") : t("vue.schedules.owner", { name: schedule.owner });
}

async function act(call: () => Promise<string | null>): Promise<void> {
  busy.value = true;
  try {
    const message = await call();
    if (message !== null) {
      feedback.notify(message);
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await readAgain(cache, ["api", "dir_schedule"]);
  }
}

function saved(report: ScheduleReport): void {
  const made = editing.value === "new";
  editing.value = null;
  feedback.notify(t(`schedules.${made ? "created" : "changed"}`, { schedule: report.schedule.name }));
  void readAgain(cache, ["api", "dir_schedule"]);
}

function closed(): void {
  editing.value = null;
  void readAgain(cache, ["api", "dir_schedule"]);
}

/** Lets a schedule run (`unhold schedule`) or holds it; the message offers to switch back, at the version this change left. */
async function switchTo(name: string, on: boolean, version: number): Promise<{ text: string; version: number }> {
  const report = await (on ? unholdSchedule : holdSchedule)({ name }, { ifMatch: version });
  await readAgain(cache, ["api", "dir_schedule"]);
  return {
    text: t(on ? "vue.schedules.now_unheld" : "vue.schedules.now_held", { name }),
    version: report.schedule.version,
  };
}

async function toggle(schedule: Schedule, on: boolean): Promise<void> {
  busy.value = true;
  try {
    const done = await switchTo(schedule.name, on, schedule.version);
    feedback.notify(done.text, "success", async () => (await switchTo(schedule.name, !on, done.version)).text);
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await readAgain(cache, ["api", "dir_schedule"]);
  }
}

const run = (schedule: Schedule) =>
  act(async () => {
    const report = await runSchedule({ name: schedule.name });
    return t("schedules.queued", { schedule: schedule.name, job: report.job ?? 0 });
  });

const remove = (schedule: Schedule) =>
  act(async () => {
    const report = await runConfirmed(
      commands.delSchedule,
      {
        title: t("vue.schedules.delete_title"),
        question: t("vue.schedules.delete_question", { name: schedule.name }),
        action: t("vue.schedules.delete"),
        danger: true,
      },
      (flags) => delSchedule({ name: schedule.name, ...flags }, { ifMatch: schedule.version }),
      () => [`${timingText(t, schedule.timing, schedule.when)}: ${schedule.line}`],
    );
    return report === null ? null : t("schedules.deleted", { schedule: schedule.name });
  });
</script>

<template>
  <PageHeader :title="t('vue.schedules.title')">
    <template v-if="editing === null" #actions>
      <ExportButton :export="exportSchedule" />
      <BButton variant="primary" @click="editing = 'new'">
        {{ t("vue.schedules.new") }}
      </BButton>
    </template>
  </PageHeader>
  <ScheduleForm v-if="editing === 'new'" @done="saved" @cancel="closed" />
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.schedules.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6]" />
  <div v-else-if="schedules.length === 0" class="card">
    <EmptyState :icon="CalendarClock" :title="t('schedules.none')" />
  </div>
  <div v-if="schedules.length > 0" class="card mb-3">
    <div class="card-body">
      <SchedulePreview :schedules="schedules" />
    </div>
  </div>
  <ul v-if="schedules.length > 0" class="list-unstyled vstack gap-3">
    <li v-for="schedule in schedules" :key="schedule.name">
      <ScheduleForm
        v-if="editing !== null && editing !== 'new' && editing.name === schedule.name"
        :schedule="schedule"
        class="mb-0"
        @done="saved"
        @cancel="closed"
      />
      <div v-else class="card">
        <div class="card-header">
          <h2 class="card-title">
            {{ schedule.name }}
          </h2>
          <div class="card-actions">
            <StatusBadge
              :tone="schedule.held ? 'secondary' : 'success'"
              :label="schedule.held ? t('vue.schedules.held') : t('vue.schedules.on')"
              dot
            />
          </div>
        </div>
        <div class="card-body">
          <p class="mb-1">
            {{ timingText(t, schedule.timing, schedule.when) }}:
            <code>{{ schedule.line }}</code>
          </p>
          <p class="mb-1">
            <template v-if="schedule.next_run">
              {{ t("vue.schedules.next", { time: format(new Date(schedule.next_run)) }) }}
            </template>
            <template v-else>
              {{ t("vue.schedules.not_planned") }}
            </template>
          </p>
          <p v-if="schedule.last_run" class="d-flex flex-wrap align-items-center gap-2 mb-1">
            {{ t("vue.schedules.last", { time: format(new Date(schedule.last_run.started)) }) }}
            <RouterLink :to="{ name: 'job', params: { job: schedule.last_run.job } }">
              {{ t("vue.jobs.title_of", { job: schedule.last_run.job, what: schedule.name }) }}
            </RouterLink>
            <StatusBadge
              :tone="BADGE[schedule.last_run.state as JobState]"
              :label="t(`jobs.state.${schedule.last_run.state}`)"
            />
          </p>
          <p class="text-secondary small mb-0">
            {{ madeBy(schedule) }}
          </p>
        </div>
        <div v-if="mine(schedule)" class="card-footer d-flex flex-wrap align-items-center gap-3">
          <BFormCheckbox
            :model-value="!schedule.held"
            switch
            :disabled="busy"
            class="mb-0"
            @update:model-value="toggle(schedule, Boolean($event))"
          >
            {{ t("vue.schedules.runs") }}
          </BFormCheckbox>
          <div class="btn-list ms-auto">
            <BButton
              size="sm"
              variant="outline-primary"
              :disabled="busy"
              @click="run(schedule)"
            >
              {{ t("vue.schedules.run") }}
            </BButton>
            <BButton
              size="sm"
              variant="outline-secondary"
              :disabled="busy"
              @click="editing = schedule"
            >
              {{ t("vue.schedules.edit") }}
            </BButton>
            <BButton
              size="sm"
              variant="outline-danger"
              :disabled="busy"
              @click="remove(schedule)"
            >
              {{ t("vue.schedules.delete") }}
            </BButton>
          </div>
        </div>
      </div>
    </li>
  </ul>
</template>
