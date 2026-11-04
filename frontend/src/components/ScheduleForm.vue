<script setup lang="ts">
// A new schedule, or the change of one (DAT-16): its command line in the one-line code editor, completed from the
// catalog, and when it runs in selection fields (every n minutes or hours, daily, weekly, monthly at a time) or as a
// cron string of its own. The fields write the cron string the server stores; the words below them say what it means. When the command would delete data, the dry run shows
// what, and the user confirms first (UI-07).
import { BAlert, BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, defineAsyncComponent, reactive, useId } from "vue";
import {
  type EditScheduleInput,
  editSchedule,
  newSchedule,
  newScheduleInput,
  type ScheduleReport,
} from "../api/generated";
import { useFeedback } from "../app/feedback";
import { useForm } from "../app/form";
import {
  commandCompletion,
  cronOf,
  EVERY,
  HOUR_STEPS,
  MINUTE_STEPS,
  newTiming,
  type Schedule,
  type Timing,
  timingText,
} from "../app/schedules";
import { useTexts } from "../texts";
import FormProblems from "./FormProblems.vue";

const CodeEditor = defineAsyncComponent(() => import("./CodeEditor.vue"));

const props = defineProps<{ schedule?: Schedule }>();
const emit = defineEmits<{ done: [report: ScheduleReport]; cancel: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const timing = reactive<Timing>({ ...(props.schedule?.timing ?? newTiming()) });
const custom = reactive({ cron: props.schedule?.when ?? "" });
const when = computed(() => cronOf(timing, custom.cron));
const words = computed(() => timingText(t, timing, when.value));

const clock = computed({
  get: () => `${String(timing.hour ?? 0).padStart(2, "0")}:${String(timing.minute ?? 0).padStart(2, "0")}`,
  set: (value: string) => {
    const [hour, minute] = value.split(":").map(Number);
    timing.hour = hour ?? 0;
    timing.minute = minute ?? 0;
  },
});

/** Sets the fields of another kind of time, keeping what still fits. */
function kind(every: Timing["every"]): void {
  timing.every = every;
  timing.count = every === "minutes" ? 15 : every === "hours" ? 1 : null;
  timing.weekday = every === "week" ? (timing.weekday ?? 1) : null;
  timing.day = every === "month" ? (timing.day ?? 1) : null;
}

/**
 * Sends after a dry run; if the command would delete something, only once the user agreed. Cancelled, the form stays
 * open with its input.
 */
async function store<T extends { dry_run?: boolean; confirm?: boolean }>(
  values: T,
  call: (input: T) => Promise<ScheduleReport>,
): Promise<void> {
  const trial = await call({ ...values, dry_run: true });
  const deletes = trial.preview.length > 0;
  if (deletes) {
    const yes = await feedback.confirm({
      title: t("vue.schedules.confirm_title"),
      question: t("vue.schedules.confirm_question"),
      action: t("vue.schedules.save"),
      danger: true,
      preview: async () => trial.preview,
    });
    if (!yes) {
      return;
    }
  }
  emit("done", await call({ ...values, ...(deletes ? { confirm: true } : {}) }));
}

const editing = props.schedule;
const form = useForm(
  newScheduleInput,
  { name: editing?.name ?? "", command: editing?.line ?? "", when: editing?.when ?? "" },
  ({ name, command }) =>
    editing === undefined
      ? store({ name, command, when: when.value }, newSchedule)
      : store({ name, command, when: when.value }, (input: EditScheduleInput) =>
          editSchedule(input, { ifMatch: editing.version }),
        ),
);

// The server's word on the command line marks the whole line; the editor comes with the form, not with the page.
const commandProblems = computed(() =>
  form.errors.command === undefined
    ? []
    : [{ from: 0, to: form.values.command.length, message: form.errors.command }],
);

async function submit(): Promise<void> {
  form.values.when = when.value;
  await form.send();
}

const everyOptions = computed(() => EVERY.map((value) => ({ value, text: t(`vue.schedules.every.${value}`) })));
const minuteOptions = MINUTE_STEPS.map((value) => ({ value, text: String(value) }));
const hourOptions = HOUR_STEPS.map((value) => ({ value, text: String(value) }));
const weekdayOptions = computed(() =>
  [1, 2, 3, 4, 5, 6, 0].map((value) => ({ value, text: t(`schedules.weekday.${value}`) })),
);
</script>

<template>
  <form class="card card-body mb-4" novalidate @submit.prevent="submit">
    <h2 class="h5">
      {{ schedule ? t("vue.schedules.edit_title", { name: schedule.name }) : t("vue.schedules.new_title") }}
    </h2>
    <FormProblems :failure="form.failure" :changed="form.changed" @reload="emit('cancel')" />
    <BFormGroup
      v-if="!schedule"
      :label="t('vue.schedules.name')"
      :label-for="`${id}-name`"
      :description="t('vue.schedules.name_hint')"
      :invalid-feedback="form.errors.name"
      :state="form.state('name')"
    >
      <BFormInput
        :id="`${id}-name`"
        v-model="form.values.name"
        :state="form.state('name')"
        required
      />
    </BFormGroup>
    <BFormGroup
      :description="t('vue.schedules.command_hint')"
      :invalid-feedback="form.errors.command"
      :state="form.state('command')"
    >
      <template #label>
        <span :id="`${id}-command`">{{ t("vue.schedules.command") }}</span>
      </template>
      <CodeEditor
        v-model="form.values.command"
        single-line
        :labelledby="`${id}-command`"
        :complete="commandCompletion"
        :problems="commandProblems"
        :state="form.state('command')"
        @enter="submit"
      />
    </BFormGroup>
    <fieldset class="mb-3">
      <legend class="form-label">
        {{ t("vue.schedules.when") }}
      </legend>
      <div class="row g-3">
        <BFormGroup :label="t('vue.schedules.every_label')" :label-for="`${id}-every`" class="col-sm-6 col-lg-3">
          <BFormSelect
            :id="`${id}-every`"
            :model-value="timing.every"
            :options="everyOptions"
            @update:model-value="kind($event as Timing['every'])"
          />
        </BFormGroup>
        <BFormGroup
          v-if="timing.every === 'minutes'"
          :label="t('vue.schedules.minutes')"
          :label-for="`${id}-count`"
          class="col-sm-6 col-lg-3"
        >
          <BFormSelect :id="`${id}-count`" v-model="timing.count" :options="minuteOptions" />
        </BFormGroup>
        <template v-if="timing.every === 'hours'">
          <BFormGroup :label="t('vue.schedules.hours')" :label-for="`${id}-count`" class="col-sm-6 col-lg-3">
            <BFormSelect :id="`${id}-count`" v-model="timing.count" :options="hourOptions" />
          </BFormGroup>
          <BFormGroup :label="t('vue.schedules.minute')" :label-for="`${id}-minute`" class="col-sm-6 col-lg-3">
            <BFormInput
              :id="`${id}-minute`"
              v-model.number="timing.minute"
              type="number"
              min="0"
              max="59"
            />
          </BFormGroup>
        </template>
        <BFormGroup
          v-if="timing.every === 'week'"
          :label="t('vue.schedules.weekday')"
          :label-for="`${id}-weekday`"
          class="col-sm-6 col-lg-3"
        >
          <BFormSelect :id="`${id}-weekday`" v-model="timing.weekday" :options="weekdayOptions" />
        </BFormGroup>
        <BFormGroup
          v-if="timing.every === 'month'"
          :label="t('vue.schedules.day')"
          :label-for="`${id}-day`"
          :description="t('vue.schedules.day_hint')"
          class="col-sm-6 col-lg-3"
        >
          <BFormInput
            :id="`${id}-day`"
            v-model.number="timing.day"
            type="number"
            min="1"
            max="31"
          />
        </BFormGroup>
        <BFormGroup
          v-if="timing.every === 'day' || timing.every === 'week' || timing.every === 'month'"
          :label="t('vue.schedules.time')"
          :label-for="`${id}-time`"
          class="col-sm-6 col-lg-3"
        >
          <BFormInput
            :id="`${id}-time`"
            v-model="clock"
            type="time"
            required
          />
        </BFormGroup>
        <BFormGroup
          v-if="timing.every === 'custom'"
          :label="t('vue.schedules.cron')"
          :label-for="`${id}-cron`"
          :description="t('vue.schedules.cron_hint')"
          :invalid-feedback="form.errors.when"
          :state="form.state('when')"
          class="col-lg-6"
        >
          <BFormInput
            :id="`${id}-cron`"
            v-model="custom.cron"
            class="code-input"
            :state="form.state('when')"
          />
        </BFormGroup>
      </div>
      <p class="mt-2 mb-0" aria-live="polite">
        {{ words }}
        <code v-if="timing.every !== 'custom'" class="ms-2">{{ when }}</code>
      </p>
      <BAlert
        v-if="timing.every !== 'custom' && form.errors.when"
        :model-value="true"
        variant="danger"
        class="mt-2"
      >
        {{ form.errors.when }}
      </BAlert>
    </fieldset>
    <div class="d-flex gap-2">
      <BButton type="submit" variant="primary" :disabled="form.busy">
        {{ t("vue.schedules.save") }}
      </BButton>
      <BButton variant="outline-secondary" @click="emit('cancel')">
        {{ t("vue.feedback.cancel") }}
      </BButton>
    </div>
  </form>
</template>
