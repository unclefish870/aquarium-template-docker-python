<script setup lang="ts">
// The sign-in (UI-03, SEC-09): name and password, then the second factor if the account has one, or its setup when
// administrators must have one (block two-factor). Each step sends its form to the API and shows the answer in place:
// a refusal at its field or above the form, the wait of the sign-in throttle counting down. Signed in, the browser
// opens the page the sign-in was asked for. Django decides every step; the island only shows them.
import {
  LogIn,
  ShieldCheck, // aquarium:block two-factor
} from "@lucide/vue";
import { BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { nextTick, reactive, ref, useId } from "vue";
import type { SignInStep } from "../api/generated";
import { useTexts } from "../texts";
import QrCode from "../two-factor/QrCode.vue"; // aquarium:block two-factor
import { browser } from "./browser";
import { type Failure, failure, islandCalls } from "./calls";
import type { SignInStart } from "./start";
import WaitAlert from "./WaitAlert.vue";

const props = defineProps<{ start: SignInStart }>();

const { t } = useTexts();
const id = useId();
const calls = islandCalls(props.start.csrf_cookie);

const step = ref<"password" | SignInStep["step"]>("password");
const form = reactive({ username: "", password: "", code: "" });
// The step's answer: the key and QR code of the setup, the recovery codes, where it leads.
const answer = ref<SignInStep | null>(null);
// A refusal of the whole form, and one of the code's field.
const message = ref<string | null>(null);
const wrongCode = ref<string | null>(null);
// The throttle's wait; a new wait counts down anew (`turn`).
const wait = ref<{ seconds: number; turn: number } | null>(null);
const locked = ref(false);
const busy = ref(false);

async function send(call: () => Promise<SignInStep>): Promise<void> {
  busy.value = true;
  message.value = wrongCode.value = null;
  wait.value = null;
  try {
    const next = await call();
    if (next.step === "done") {
      browser.open(next.next); // the button stays locked while the app loads
      return;
    }
    answer.value = next;
    form.code = "";
    await show(next.step);
  } catch (error) {
    await refused(failure(error, t));
  }
  busy.value = false;
}

async function refused(found: Failure): Promise<void> {
  if (found.kind === "wait") {
    wait.value = { seconds: found.seconds, turn: (wait.value?.turn ?? 0) + 1 };
    locked.value = true;
  } else if (step.value !== "password" && found.status === 401 && found.argument === null) {
    await restart(); // the second step took too long: again with the password
    message.value = found.message;
  } else if (found.argument === "code") {
    wrongCode.value = found.message;
  } else {
    message.value = found.message;
  }
}

/** Shows a step with the focus on its first field, so that the keyboard goes on there. */
async function show(next: typeof step.value): Promise<void> {
  step.value = next;
  await nextTick();
  const field = next === "password" ? "username" : "code";
  document.getElementById(`${id}-${field}`)?.focus();
}

async function restart(): Promise<void> {
  form.password = form.code = "";
  message.value = wrongCode.value = null;
  answer.value = null;
  await show("password");
}

const signIn = () =>
  send(() => calls.signIn({ username: form.username, password: form.password, next: props.start.next }));
// aquarium:begin block two-factor
const sendCode = () =>
  send(() =>
    step.value === "enroll"
      ? calls.signInEnroll({ code: form.code.trim() })
      : calls.signInCode({ code: form.code.trim() }),
  );
// aquarium:end block two-factor
</script>

<template>
  <div class="card card-md">
    <div class="card-body">
      <template v-if="step === 'password'">
        <h1 class="h3 text-center mb-4">
          {{ t("web.login.title") }}
        </h1>
        <form class="vstack gap-3" @submit.prevent="signIn">
          <div v-if="message !== null" class="alert alert-danger mb-0" role="alert">
            {{ message }}
          </div>
          <WaitAlert
            v-if="wait !== null"
            :key="wait.turn"
            :seconds="wait.seconds"
            @over="locked = false"
          />
          <BFormGroup :label="t('web.django.login.username')" :label-for="`${id}-username`" class="mb-0">
            <BFormInput
              :id="`${id}-username`"
              v-model="form.username"
              autocomplete="username"
              autocapitalize="none"
              required
            />
          </BFormGroup>
          <BFormGroup :label="t('web.login.password')" :label-for="`${id}-password`" class="mb-0">
            <BFormInput
              :id="`${id}-password`"
              v-model="form.password"
              type="password"
              autocomplete="current-password"
              required
            />
          </BFormGroup>
          <BButton type="submit" variant="primary" :disabled="busy || locked">
            <LogIn class="icon" aria-hidden="true" /> {{ t("web.login.submit") }}
          </BButton>
        </form>
      </template>
      <!-- aquarium:begin block two-factor -->
      <template v-else-if="step === 'recovery' && answer !== null">
        <h1 class="h3 text-center mb-4">
          {{ t("web.two_factor.recovery_title") }}
        </h1>
        <p>{{ t("web.two_factor.recovery") }}</p>
        <ul class="list-unstyled mb-3">
          <li v-for="one in answer.recovery_codes" :key="one">
            <code>{{ one }}</code>
          </li>
        </ul>
        <a class="btn btn-primary" :href="answer.next">{{ t("web.two_factor.continue") }}</a>
      </template>
      <template v-else>
        <h1 class="h3 text-center mb-4">
          {{ step === "enroll" ? t("web.two_factor.required_title") : t("web.two_factor.title") }}
        </h1>
        <template v-if="step === 'enroll' && answer?.qr && answer.secret">
          <p>{{ t("web.two_factor.required") }}</p>
          <p class="text-center">
            <QrCode :side="answer.qr.side" :path="answer.qr.path" />
          </p>
          <p class="mb-1">
            {{ t("web.two_factor.secret") }}
          </p>
          <p>
            <code>{{ answer.secret }}</code>
          </p>
        </template>
        <form class="vstack gap-3" @submit.prevent="sendCode">
          <div v-if="message !== null" class="alert alert-danger mb-0" role="alert">
            {{ message }}
          </div>
          <WaitAlert
            v-if="wait !== null"
            :key="wait.turn"
            :seconds="wait.seconds"
            @over="locked = false"
          />
          <BFormGroup
            :label="step === 'enroll' ? t('web.two_factor.first_code') : t('web.two_factor.code')"
            :label-for="`${id}-code`"
            :description="step === 'enroll' ? undefined : t('web.two_factor.code_hint')"
            :invalid-feedback="wrongCode ?? undefined"
            :state="wrongCode === null ? null : false"
            class="mb-0"
          >
            <BFormInput
              :id="`${id}-code`"
              v-model="form.code"
              autocomplete="one-time-code"
              :inputmode="step === 'enroll' ? 'numeric' : undefined"
              autocapitalize="none"
              spellcheck="false"
              required
              :state="wrongCode === null ? null : false"
            />
          </BFormGroup>
          <BButton type="submit" variant="primary" :disabled="busy || locked">
            <ShieldCheck class="icon" aria-hidden="true" />
            {{ step === "enroll" ? t("web.two_factor.enroll") : t("web.two_factor.submit") }}
          </BButton>
          <BButton variant="link" @click="restart">
            {{ t("web.two_factor.restart") }}
          </BButton>
        </form>
      </template>
      <!-- aquarium:end block two-factor -->
    </div>
  </div>
</template>
