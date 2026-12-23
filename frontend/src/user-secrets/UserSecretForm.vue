<script setup lang="ts">
// The form that stores an entry or replaces it (SEC-05, block `user-secrets`): the login name, if one goes with it, and
// the secret, which is typed anew every time, since the server never gives it back. Storing asks for the signed-in
// user's password first (`reauthenticate`).
import { BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { reactive, ref, useId } from "vue";
import { commands, editUserSecret } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import type { Label, UserSecret } from "./user-secrets";

const props = defineProps<{ secret: UserSecret; label: Label }>();
const emit = defineEmits<{ stored: []; cancel: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const form = reactive({ login: props.secret.login ?? "", secret: "" });
const wrong = reactive<{ login?: string; secret?: string }>({});
const busy = ref(false);

async function store(): Promise<void> {
  const login = form.login.trim();
  wrong.login = props.secret.with_login && login === "" ? t("vue.form.required") : undefined;
  wrong.secret = form.secret.trim() === "" ? t("vue.form.required") : undefined;
  if (wrong.login ?? wrong.secret) {
    return;
  }
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.editUserSecret,
      {
        title: props.label.name,
        question: t("vue.user_secrets.save_question", { name: props.label.name }),
        action: t("vue.user_secrets.save"),
      },
      () =>
        editUserSecret({
          name: props.secret.name,
          secret: form.secret,
          ...(props.secret.with_login ? { login } : {}),
        }),
    );
    if (report !== null) {
      form.secret = "";
      feedback.notify(t("user_secrets.stored", { name: props.label.name, user: report.user }));
      emit("stored");
    }
  } catch (error) {
    const argument = error instanceof ApiError ? error.report?.argument : undefined;
    if (argument === "login" || argument === "secret") {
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
  <form class="card" novalidate @submit.prevent="store">
    <div class="card-header">
      <h2 class="card-title">
        {{ label.name }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <p class="text-secondary mb-0">
        {{ label.purpose }}
      </p>
      <BFormGroup
        v-if="secret.with_login"
        :label="t('vue.user_secrets.login')"
        :label-for="`${id}-login`"
        :invalid-feedback="wrong.login"
        :state="wrong.login ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-login`"
          v-model="form.login"
          autocomplete="off"
          :state="wrong.login ? false : null"
        />
      </BFormGroup>
      <BFormGroup
        :label="t('vue.user_secrets.secret')"
        :label-for="`${id}-secret`"
        :description="t('vue.user_secrets.secret_help')"
        :invalid-feedback="wrong.secret"
        :state="wrong.secret ? false : null"
        class="mb-0"
      >
        <BFormInput
          :id="`${id}-secret`"
          v-model="form.secret"
          type="password"
          autocomplete="off"
          :state="wrong.secret ? false : null"
        />
      </BFormGroup>
    </div>
    <div class="card-footer btn-list">
      <BButton type="submit" variant="primary" :disabled="busy">
        {{ t("vue.user_secrets.save") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="busy" @click="emit('cancel')">
        {{ t("vue.feedback.cancel") }}
      </BButton>
    </div>
  </form>
</template>
