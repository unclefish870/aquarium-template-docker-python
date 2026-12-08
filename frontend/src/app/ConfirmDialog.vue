<script setup lang="ts">
// The dialog of confirm() (UI-07): what the dry run found, then the question; for a command marked
// `reauthenticate` with the signed-in user's password, which goes to POST /api/v1/confirmation first (SEC-09). Wrong
// passwords count in the sign-in throttle; the server's message says how long to wait. A value the command changes
// shows before and after, word by word. An option of the request shows as a checkbox once the dry run offers it.
import { BAlert, BButton, BFormCheckbox, BFormGroup, BFormInput, BModal, BPlaceholder } from "bootstrap-vue-next";
import { computed, ref, shallowRef, useId, watch } from "vue";
import { confirmation, confirmationInput } from "../api/generated";
import WordDiff from "../components/WordDiff.vue";
import { type PreviewLine, problem, useFeedback } from "./feedback";
import { useForm } from "./form";
import { useTexts } from "./session";

const feedback = useFeedback();
const { t } = useTexts();
const id = useId();
const lines = shallowRef<readonly PreviewLine[] | null>(null);
const failed = ref<string | null>(null);
const chosen = ref(false);
const form = useForm(confirmationInput, { password: "" }, (values) => confirmation(values));

const asking = computed(() => feedback.asking);
// The dry run has to be there before the command may run.
const ready = computed(
  () => asking.value !== null && (asking.value.preview === undefined || lines.value !== null),
);
const offered = computed(() => ready.value && failed.value === null && asking.value?.option?.offered() === true);

watch(asking, async (now) => {
  lines.value = null;
  failed.value = null;
  chosen.value = false;
  form.reset({ password: "" });
  if (now?.preview === undefined) {
    return;
  }
  try {
    const found = await now.preview();
    if (feedback.asking === now) {
      lines.value = found;
    }
  } catch (error) {
    if (feedback.asking === now) {
      failed.value = problem(error, t);
    }
  }
});

async function yes(): Promise<void> {
  const now = asking.value;
  if (now === null || !ready.value) {
    return;
  }
  if (now.password && !(await form.send())) {
    return;
  }
  now.answer(true, offered.value && chosen.value);
}

function closed(shown: boolean): void {
  if (!shown) {
    asking.value?.answer(false);
  }
}
</script>

<template>
  <BModal
    :model-value="asking !== null"
    :title="asking?.title ?? ''"
    :header-close-label="t('vue.feedback.close')"
    centered
    @update:model-value="closed"
  >
    <template v-if="asking !== null">
      <section v-if="asking.preview" :aria-busy="!ready && failed === null" class="mb-3">
        <h3 class="h6">
          {{ t("vue.feedback.preview") }}
        </h3>
        <BAlert v-if="failed !== null" :model-value="true" variant="danger">
          {{ failed }}
        </BAlert>
        <ul v-else-if="lines !== null && lines.length > 0" class="mb-0">
          <li v-for="(line, index) in lines" :key="index">
            <template v-if="typeof line === 'string'">
              {{ line }}
            </template>
            <template v-else>
              <code>{{ line.label }}</code>: <WordDiff :before="line.before" :after="line.after" />
            </template>
          </li>
        </ul>
        <p v-else-if="lines !== null" class="mb-0">
          {{ t("vue.feedback.nothing") }}
        </p>
        <p v-else class="placeholder-glow mb-0">
          <BPlaceholder cols="8" />
          <BPlaceholder cols="6" />
        </p>
      </section>
      <p :class="{ 'mb-0': !asking.password && !offered }">
        {{ asking.question }}
      </p>
      <BFormCheckbox v-if="offered && asking.option" v-model="chosen" :class="{ 'mb-3': asking.password }">
        {{ asking.option.label }}
      </BFormCheckbox>
      <form
        v-if="asking.password"
        :id="`${id}-form`"
        novalidate
        @submit.prevent="yes"
      >
        <BFormGroup
          :label="t('vue.feedback.password')"
          :label-for="`${id}-password`"
          :description="t('vue.feedback.password_hint')"
          :invalid-feedback="form.errors.password"
          :state="form.state('password')"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-password`"
            v-model="form.values.password"
            type="password"
            autocomplete="current-password"
            :state="form.state('password')"
            autofocus
          />
        </BFormGroup>
        <BAlert
          v-if="form.failure !== null"
          :model-value="true"
          variant="danger"
          class="mt-3 mb-0"
        >
          {{ form.failure }}
        </BAlert>
      </form>
    </template>
    <template #footer>
      <!-- Only while it asks: the action's button has no label otherwise. -->
      <template v-if="asking !== null">
        <BButton variant="secondary" @click="closed(false)">
          {{ t("vue.feedback.cancel") }}
        </BButton>
        <BButton
          :variant="asking.danger ? 'danger' : 'primary'"
          :disabled="!ready || failed !== null || form.busy"
          @click="yes"
        >
          {{ asking.action }}
        </BButton>
      </template>
    </template>
  </BModal>
</template>
