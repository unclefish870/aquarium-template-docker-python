<script setup lang="ts">
// The dialog that creates or edits a connection (UI-20): its address, the way a call
// signs in of those its need offers, the header of the way `header`, the pinned host key of an SFTP server, and the
// time limit; or, on its own, its secret, which is sent once and never shown again (a private key only as the Docker
// secret). Every change asks for the signed-in user's password first
// (`reauthenticate`). An address without TLS works, and the dialog says plainly that calls and their secret then travel
// readable.
import { BAlert, BButton, BFormGroup, BFormInput, BFormSelect, BModal } from "bootstrap-vue-next";
import { computed, reactive, ref, useId, watch } from "vue";
import { commands, editConnection, editConnectionSecret, newConnection } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import {
  type Connection,
  type NewConnectionForm,
  type OfferedNeed,
  editForm,
  editInput,
  newConnectionForm,
  newConnectionInput,
} from "./connections";

const props = withDefaults(
  defineProps<{
    connection: Connection | null;
    secret: boolean;
    needs?: readonly OfferedNeed[];
    creating?: boolean;
  }>(),
  { needs: () => [], creating: false },
);
const emit = defineEmits<{ saved: []; cancel: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const form = reactive<NewConnectionForm>({
  name: "",
  need: "",
  url: "",
  auth: "none",
  header: "",
  timeout: 30,
  hostKey: "",
});
const secretValue = ref("");
const wrong = ref<string | undefined>(undefined);
const wrongField = ref<string | null>(null);
const busy = ref(false);

const selectedNeed = computed<OfferedNeed | null>(
  () => props.needs.find((item) => item.name === form.need) ?? props.needs[0] ?? null,
);
const needOptions = computed(() =>
  props.needs.map((item) => ({ value: item.name, text: t(`status.connection_name.${item.name}`) })),
);

watch(
  () => [props.connection, props.creating] as const,
  ([connection, creating]) => {
    if (creating && props.needs[0] !== undefined) {
      Object.assign(form, newConnectionForm(props.needs[0]));
    } else if (connection !== null) {
      Object.assign(form, { name: connection.name, need: connection.need, ...editForm(connection) });
    }
    secretValue.value = "";
    wrong.value = undefined;
    wrongField.value = null;
  },
);

watch(
  () => form.need,
  () => {
    if (!props.creating || selectedNeed.value === null) {
      return;
    }
    if (!selectedNeed.value.auth_offered.includes(form.auth)) {
      form.auth = selectedNeed.value.auth_offered[0] ?? "none";
    }
  },
);

const open = computed(() => props.creating || props.connection !== null);
const purpose = computed(() =>
  props.creating ? (selectedNeed.value?.purpose ?? "") : (props.connection?.purpose ?? ""),
);
const authOffered = computed(() =>
  props.creating ? (selectedNeed.value?.auth_offered ?? []) : (props.connection?.auth_offered ?? []),
);
const ways = computed(() =>
  authOffered.value.map((value) => ({ value, text: t(`connections.auth.${value}`) })),
);
const plain = computed(() => form.url.trim().startsWith("http://"));
// An SFTP server: an address with a user, its pinned host key, and a private key only as the Docker secret.
const sftp = computed(() => !props.creating && props.connection?.kind === "sftp");
const keyOnlyDocker = computed(() => props.connection?.auth === "key");
// Its secret cannot be set here at all: the dialog only says so.
const onlyTold = computed(() => props.secret && !props.creating && keyOnlyDocker.value);
const urlWrong = computed(
  () => wrong.value !== undefined && wrongField.value !== "name" && wrongField.value !== "host_key",
);
const title = computed(() => {
  if (props.creating) {
    return t("vue.connections.new_connection");
  }
  const connection = props.connection;
  if (connection === null) {
    return "";
  }
  const name = connection.multiple ? connection.name : t(`status.connection_name.${connection.name}`);
  return t(props.secret ? "vue.connections.secret_title" : "vue.connections.edit_title", { connection: name });
});

async function save(): Promise<void> {
  if (!open.value) {
    return;
  }
  busy.value = true;
  try {
    if (props.creating) {
      const input = newConnectionInput(form);
      const report = await runConfirmed(
        commands.newConnection,
        {
          title: title.value,
          question: t("vue.connections.new_question", { connection: input.name }),
          action: t("vue.connections.create"),
        },
        () => newConnection(input),
      );
      if (report !== null) {
        feedback.notify(t("connections.created", { connection: report.connection.name }));
        emit("saved");
      }
      return;
    }
    const connection = props.connection;
    if (connection === null) {
      return;
    }
    const named = { connection: connection.name };
    const report = props.secret
      ? await runConfirmed(
          commands.editConnectionSecret,
          { title: title.value, question: t("vue.connections.secret_question", named), action: t("vue.connections.save") },
          () => editConnectionSecret({ name: connection.name, secret: secretValue.value }),
        )
      : await runConfirmed(
          commands.editConnection,
          { title: title.value, question: t("vue.connections.edit_question", named), action: t("vue.connections.save") },
          () => editConnection(editInput(connection.name, form, sftp.value)),
        );
    if (report !== null) {
      feedback.notify(t(props.secret ? "connections.secret_set" : "connections.changed", named));
      emit("saved");
    }
  } catch (error) {
    if (error instanceof ApiError && error.report?.argument) {
      wrong.value = problem(error, t);
      wrongField.value = error.report.argument;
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
    :model-value="open"
    :title="title"
    centered
    @hidden="emit('cancel')"
  >
    <form
      v-if="open"
      :id="`${id}-form`"
      class="vstack gap-3"
      novalidate
      @submit.prevent="save"
    >
      <p v-if="purpose" class="text-secondary mb-0">
        {{ purpose }}
      </p>
      <template v-if="onlyTold">
        <BAlert :model-value="true" variant="info" class="mb-0">
          {{ t("vue.connections.key_docker_only", { connection: connection?.name ?? "" }) }}
        </BAlert>
      </template>
      <template v-else-if="secret && !creating">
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
          v-if="creating && needOptions.length > 1"
          :label="t('vue.connections.need')"
          :label-for="`${id}-need`"
          class="mb-0"
        >
          <BFormSelect :id="`${id}-need`" v-model="form.need" :options="needOptions" />
        </BFormGroup>
        <BFormGroup
          v-if="creating"
          :label="t('vue.connections.connection_name')"
          :label-for="`${id}-name`"
          :description="t('vue.connections.connection_name_help')"
          :invalid-feedback="wrongField === 'name' ? wrong : undefined"
          :state="wrongField === 'name' ? false : null"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-name`"
            v-model="form.name"
            autocomplete="off"
            :state="wrongField === 'name' ? false : null"
          />
        </BFormGroup>
        <BFormGroup
          :label="t('vue.connections.url')"
          :label-for="`${id}-url`"
          :description="t(sftp ? 'vue.connections.url_help_sftp' : 'vue.connections.url_help')"
          :invalid-feedback="urlWrong ? wrong : undefined"
          :state="urlWrong ? false : null"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-url`"
            v-model="form.url"
            :type="sftp ? 'text' : 'url'"
            autocomplete="off"
            :state="urlWrong ? false : null"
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
          v-if="sftp"
          :label="t('vue.connections.host_key')"
          :label-for="`${id}-host-key`"
          :description="t('vue.connections.host_key_help')"
          :invalid-feedback="wrongField === 'host_key' ? wrong : undefined"
          :state="wrongField === 'host_key' ? false : null"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-host-key`"
            v-model="form.hostKey"
            autocomplete="off"
            spellcheck="false"
            :state="wrongField === 'host_key' ? false : null"
          />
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
            max="600"
          />
        </BFormGroup>
      </template>
    </form>
    <template #footer>
      <BButton variant="outline-secondary" :disabled="busy" @click="emit('cancel')">
        {{ t(onlyTold ? "vue.feedback.close" : "vue.feedback.cancel") }}
      </BButton>
      <BButton
        v-if="!onlyTold"
        type="submit"
        :form="`${id}-form`"
        variant="primary"
        :disabled="busy"
      >
        {{ t(creating ? "vue.connections.create" : "vue.connections.save") }}
      </BButton>
    </template>
  </BModal>
</template>
