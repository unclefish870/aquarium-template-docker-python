<script setup lang="ts">
// The dialog that sets a connection (UI-20, block `external-connections`): its address, the way a call signs in of
// those its need offers, the header of the way `header`, and the time limit; or, on its own, its secret, which is
// sent once and never shown again. Both ask for the own password first (`reauthenticate`). An address without TLS
// works, and the dialog says plainly that calls and their secret then travel readable.
import { BAlert, BButton, BFormGroup, BFormInput, BFormSelect, BModal } from "bootstrap-vue-next";
import { computed, reactive, ref, useId, watch } from "vue";
import { commands, editConnection, editConnectionSecret } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import { type Connection, type EditForm, editForm, editInput } from "./connections";

const props = defineProps<{ connection: Connection | null; secret: boolean }>();
const emit = defineEmits<{ saved: []; cancel: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const form = reactive<EditForm>({ url: "", auth: "none", header: "", timeout: 30 });
const secretValue = ref("");
const wrong = ref<string | undefined>(undefined);
const busy = ref(false);
watch(
  () => props.connection,
  (connection) => {
    if (connection !== null) {
      Object.assign(form, editForm(connection));
    }
    secretValue.value = "";
    wrong.value = undefined;
  },
);

const ways = computed(() =>
  (props.connection?.auth_offered ?? []).map((value) => ({ value, text: t(`connections.auth.${value}`) })),
);
const plain = computed(() => form.url.trim().startsWith("http://"));
const title = computed(() => {
  const name = props.connection === null ? "" : t(`status.connection_name.${props.connection.name}`);
  return t(props.secret ? "vue.connections.secret_title" : "vue.connections.edit_title", { connection: name });
});

async function save(): Promise<void> {
  const connection = props.connection;
  if (connection === null) {
    return;
  }
  const named = { connection: connection.name };
  busy.value = true;
  try {
    const report = props.secret
      ? await runConfirmed(
          commands.editConnectionSecret,
          { title: title.value, question: t("vue.connections.secret_question", named), action: t("vue.connections.save") },
          () => editConnectionSecret({ name: connection.name, secret: secretValue.value }),
        )
      : await runConfirmed(
          commands.editConnection,
          { title: title.value, question: t("vue.connections.edit_question", named), action: t("vue.connections.save") },
          () => editConnection(editInput(connection.name, form)),
        );
    if (report !== null) {
      feedback.notify(t(props.secret ? "connections.secret_set" : "connections.changed", named));
      emit("saved");
    }
  } catch (error) {
    if (error instanceof ApiError && error.report?.argument) {
      wrong.value = problem(error, t);
    } else {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <BModal
    :model-value="connection !== null"
    :title="title"
    centered
    @hidden="emit('cancel')"
  >
    <form
      v-if="connection !== null"
      :id="`${id}-form`"
      class="vstack gap-3"
      novalidate
      @submit.prevent="save"
    >
      <p class="text-secondary mb-0">
        {{ connection.purpose }}
      </p>
      <template v-if="secret">
        <BFormGroup
          :label="t('vue.connections.secret_label')"
          :label-for="`${id}-secret`"
          :description="t('vue.connections.secret_help')"
          :invalid-feedback="wrong"
          :state="wrong ? false : null"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-secret`"
            v-model="secretValue"
            type="password"
            autocomplete="off"
            :state="wrong ? false : null"
          />
        </BFormGroup>
      </template>
      <template v-else>
        <BFormGroup
          :label="t('vue.connections.url')"
          :label-for="`${id}-url`"
          :description="t('vue.connections.url_help')"
          :invalid-feedback="wrong"
          :state="wrong ? false : null"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-url`"
            v-model="form.url"
            type="url"
            autocomplete="off"
            :state="wrong ? false : null"
          />
        </BFormGroup>
        <BAlert
          v-if="plain"
          :model-value="true"
          variant="warning"
          class="mb-0"
        >
          {{ t("vue.connections.plain_warning") }}
        </BAlert>
        <BFormGroup :label="t('vue.connections.sign_in')" :label-for="`${id}-auth`" class="mb-0">
          <BFormSelect :id="`${id}-auth`" v-model="form.auth" :options="ways" />
        </BFormGroup>
        <BFormGroup
          v-if="form.auth === 'header'"
          :label="t('vue.connections.header')"
          :label-for="`${id}-header`"
          :description="t('vue.connections.header_help')"
          class="mb-0"
        >
          <BFormInput :id="`${id}-header`" v-model="form.header" autocomplete="off" />
        </BFormGroup>
        <BFormGroup
          :label="t('vue.connections.timeout')"
          :label-for="`${id}-timeout`"
          :description="t('vue.connections.timeout_help')"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-timeout`"
            v-model.number="form.timeout"
            type="number"
            min="1"
            max="120"
          />
        </BFormGroup>
      </template>
    </form>
    <template #footer>
      <BButton variant="outline-secondary" :disabled="busy" @click="emit('cancel')">
        {{ t("vue.feedback.cancel") }}
      </BButton>
      <BButton
        type="submit"
        :form="`${id}-form`"
        variant="primary"
        :disabled="busy"
      >
        {{ t("vue.connections.save") }}
      </BButton>
    </template>
  </BModal>
</template>
