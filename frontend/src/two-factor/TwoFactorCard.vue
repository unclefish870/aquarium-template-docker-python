<script setup lang="ts">
// Two-factor sign-in of the signed-in user's account (block two-factor, SEC-09): set it up with the QR code for an
// authenticator app and the first code, see the recovery codes once, switch it off again. Each step asks for the
// signed-in user's password first, as the commands demand. The QR code is the same as at the sign-in (QrCode.vue).
import { ShieldCheck } from "@lucide/vue";
import { BAlert, BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { ref, useId } from "vue";
import {
  commands,
  delTwoFactor,
  editTwoFactor,
  newTwoFactor,
  type TwoFactorSetup,
} from "../api/generated";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { useTexts } from "../texts";
import StatusBadge from "../components/StatusBadge.vue";
import QrCode from "./QrCode.vue";

defineProps<{ enabled: boolean }>();
const emit = defineEmits<{ changed: [] }>();

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const setup = ref<TwoFactorSetup | null>(null);
const code = ref("");
const wrong = ref<string | null>(null);
const recovery = ref<readonly string[]>([]);
const busy = ref(false);

async function act(call: () => Promise<void>): Promise<void> {
  busy.value = true;
  try {
    await call();
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

const begin = () =>
  act(async () => {
    setup.value = await runConfirmed(
      commands.newTwoFactor,
      {
        title: t("vue.two_factor.set_up"),
        question: t("vue.two_factor.set_up_question"),
        action: t("vue.two_factor.continue"),
      },
      () => newTwoFactor({}),
    );
    code.value = "";
    wrong.value = null;
  });

async function enroll(): Promise<void> {
  busy.value = true;
  wrong.value = null;
  try {
    const report = await editTwoFactor({ code: code.value.trim() });
    recovery.value = report.recovery_codes;
    setup.value = null;
    emit("changed");
  } catch (error) {
    wrong.value = problem(error, t);
  } finally {
    busy.value = false;
  }
}

const switchOff = () =>
  act(async () => {
    const report = await runConfirmed(
      commands.delTwoFactor,
      {
        title: t("vue.two_factor.off_title"),
        question: t("vue.two_factor.off_question"),
        action: t("vue.two_factor.switch_off"),
        danger: true,
      },
      (flags) => delTwoFactor({ ...flags }),
    );
    if (report !== null) {
      recovery.value = [];
      feedback.notify(t("vue.two_factor.switched_off"));
      emit("changed");
    }
  });
</script>

<template>
  <section class="card">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.two_factor.title") }}
      </h2>
      <div class="card-actions">
        <StatusBadge
          :tone="enabled ? 'success' : 'secondary'"
          :label="enabled ? t('vue.two_factor.on') : t('vue.two_factor.off')"
          dot
        />
      </div>
    </div>
    <div class="card-body vstack gap-3">
      <template v-if="recovery.length > 0">
        <BAlert :model-value="true" variant="success" class="mb-0">
          {{ t("web.two_factor.recovery") }}
        </BAlert>
        <ul class="list-unstyled mb-0">
          <li v-for="one in recovery" :key="one">
            <code>{{ one }}</code>
          </li>
        </ul>
        <div>
          <BButton variant="primary" @click="recovery = []">
            {{ t("web.two_factor.continue") }}
          </BButton>
        </div>
      </template>
      <template v-else-if="setup !== null">
        <p class="mb-0">
          {{ t("vue.two_factor.scan") }}
        </p>
        <QrCode :side="setup.qr_side" :path="setup.qr_path" />
        <p class="mb-0">
          {{ t("web.two_factor.secret") }} <code>{{ setup.secret }}</code>
        </p>
        <form novalidate class="vstack gap-3" @submit.prevent="enroll">
          <BFormGroup
            :label="t('web.two_factor.first_code')"
            :label-for="`${id}-code`"
            :invalid-feedback="wrong ?? undefined"
            :state="wrong === null ? null : false"
            class="mb-0"
          >
            <BFormInput
              :id="`${id}-code`"
              v-model="code"
              autocomplete="one-time-code"
              inputmode="numeric"
              :state="wrong === null ? null : false"
              autofocus
            />
          </BFormGroup>
          <div class="btn-list">
            <BButton type="submit" variant="primary" :disabled="busy || code.trim() === ''">
              <ShieldCheck class="icon" aria-hidden="true" />
              {{ t("web.two_factor.enroll") }}
            </BButton>
            <BButton variant="outline-secondary" :disabled="busy" @click="setup = null">
              {{ t("vue.feedback.cancel") }}
            </BButton>
          </div>
        </form>
      </template>
      <template v-else>
        <p class="mb-0">
          {{ t(enabled ? "vue.two_factor.intro_on" : "vue.two_factor.intro_off") }}
        </p>
        <div>
          <BButton
            v-if="enabled"
            variant="outline-danger"
            :disabled="busy"
            @click="switchOff"
          >
            {{ t("vue.two_factor.switch_off") }} …
          </BButton>
          <BButton
            v-else
            variant="primary"
            :disabled="busy"
            @click="begin"
          >
            {{ t("vue.two_factor.set_up") }} …
          </BButton>
        </div>
      </template>
    </div>
  </section>
</template>
