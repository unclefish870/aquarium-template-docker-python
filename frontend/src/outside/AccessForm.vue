<script setup lang="ts">
// The form of a new access (UI-18, SEC-09, block `external-access`): its name, a token or an OAuth client, a role of
// those the server offers (never `admin`, never more than one's own), and when it expires, 90 days preselected or
// never. What stays closed from outside stands beside it, plainly a warning for a role with commands of the level
// `admin`. Creating asks for the signed-in user's password first (`reauthenticate`); the page then shows the token
// once.
import { BButton, BFormGroup, BFormInput, BFormRadioGroup, BFormSelect } from "bootstrap-vue-next";
import { computed, reactive, ref, useId, watch } from "vue";
import { type AccessReport, commands, newAccess } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import { type AccessForm, EXPIRIES, emptyForm, newAccessInput, type Offer, strongRole } from "./accesses";
import OutsideNotice from "./OutsideNotice.vue";

const props = defineProps<{ offer: Offer | undefined }>();
const emit = defineEmits<{ created: [report: AccessReport]; cancel: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const form = reactive<AccessForm>(emptyForm(props.offer));
const wrong = reactive<{ name?: string; role?: string }>({});
const busy = ref(false);
watch(
  () => props.offer,
  (offer) => {
    if (form.role === "") {
      Object.assign(form, { ...emptyForm(offer), name: form.name });
    }
  },
);

const kinds = computed(() => [
  { value: "token", text: t("vue.accesses.kind_token") },
  { value: "client", text: t("vue.accesses.kind_client") },
]);
const roles = computed(() => (props.offer?.roles ?? []).map((role) => ({ value: role.name, text: role.name })));
const expiries = computed(() =>
  EXPIRIES.map((value) => ({
    value,
    text: value === "never" ? t("vue.accesses.never") : t("vue.accesses.days", { count: value }),
  })),
);
const strong = computed(() => strongRole(props.offer, form.role));

async function create(): Promise<void> {
  wrong.name = form.name.trim() === "" ? t("vue.form.required") : undefined;
  wrong.role = form.role === "" ? t("vue.accesses.no_role") : undefined;
  if (wrong.name ?? wrong.role) {
    return;
  }
  const input = newAccessInput(form);
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.newAccess,
      {
        title: t("vue.accesses.new"),
        question: t("vue.accesses.new_question", { access: input.name, role: input.role }),
        action: t("vue.accesses.create"),
      },
      () => newAccess(input),
    );
    if (report !== null) {
      Object.assign(form, emptyForm(props.offer));
      emit("created", report);
    }
  } catch (error) {
    const argument = error instanceof ApiError ? error.report?.argument : undefined;
    if (argument === "name" || argument === "role") {
      wrong[argument] = problem(error, t);
    } else {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <form class="card" novalidate @submit.prevent="create">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.accesses.new") }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <BFormGroup
        :label="t('vue.accesses.name')"
        :label-for="`${id}-name`"
        :description="t('vue.accesses.name_rule')"
        :invalid-feedback="wrong.name"
        :state="wrong.name ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-name`"
          v-model="form.name"
          autocomplete="off"
          :state="wrong.name ? false : null"
        />
      </BFormGroup>
      <BFormGroup :label="t('vue.accesses.kind')" :description="t(`vue.accesses.kind_${form.kind}_help`)" class="mb-0">
        <BFormRadioGroup v-model="form.kind" :name="`${id}-kind`" :options="kinds" />
      </BFormGroup>
      <BFormGroup
        :label="t('vue.accesses.role')"
        :label-for="`${id}-role`"
        :invalid-feedback="wrong.role"
        :state="wrong.role ? false : null"
        class="mb-0"
      >
        <BFormSelect
          :id="`${id}-role`"
          v-model="form.role"
          :options="roles"
          :disabled="roles.length === 0"
          :state="wrong.role ? false : null"
        />
      </BFormGroup>
      <OutsideNotice :strong="strong" class="mb-0" />
      <BFormGroup :label="t('vue.accesses.expiry')" :label-for="`${id}-expiry`" class="mb-0">
        <BFormSelect :id="`${id}-expiry`" v-model="form.expiry" :options="expiries" />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy || roles.length === 0">
        {{ t("vue.accesses.create") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="emit('cancel')">
        {{ t("vue.feedback.cancel") }}
      </BButton>
    </div>
  </form>
</template>
