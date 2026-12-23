<script setup lang="ts">
// The question of a job that waits for a person (DAT-10): the question, how long it waits, and for an account that may
// answer it the field for what it asks to enter, approve and reject. The answer names the question it was given for,
// so that a job that asks another one by now refuses it; the field is emptied for every new question.
import { BButton, BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId, watch } from "vue";
import { useJobActions } from "./job-actions";
import { decidable, type Job, messageParams } from "./jobs";
import type { Session } from "../api/generated";
import { useTexts } from "./session";

const props = defineProps<{ job: Job; account: Session["account"] | undefined }>();

const { t, format } = useTexts();
const id = useId();
const actions = useJobActions();
const input = ref("");
const asked = computed(() => props.job.approval);
const allowed = computed(() => props.account !== undefined && decidable(props.job, props.account));

watch(
  () => asked.value?.id,
  () => {
    input.value = "";
  },
);

function approve(): void {
  if (asked.value !== null) {
    void actions.approve(props.job.id, asked.value.id, asked.value.needs_input ? input.value : undefined);
  }
}
</script>

<template>
  <form v-if="asked" @submit.prevent="approve">
    <p :id="`${id}-question`" class="mb-1">
      {{ t(`approval.${asked.question}`, messageParams(asked.params)) }}
    </p>
    <p class="text-secondary mb-2">
      {{ t("vue.jobs.until", { time: format(new Date(asked.expires)) }) }}
    </p>
    <div v-if="allowed" class="d-flex flex-wrap align-items-center gap-2">
      <div v-if="asked.needs_input">
        <BFormInput
          v-model="input"
          type="text"
          autocomplete="off"
          required
          :aria-label="t('vue.jobs.input')"
          :aria-describedby="`${id}-question`"
        />
      </div>
      <BButton type="submit" variant="primary" :disabled="actions.busy.value || (asked.needs_input && input === '')">
        {{ t("vue.jobs.approve") }}
      </BButton>
      <BButton variant="outline-danger" :disabled="actions.busy.value" @click="actions.reject(job.id)">
        {{ t("vue.jobs.reject") }}
      </BButton>
    </div>
  </form>
</template>
