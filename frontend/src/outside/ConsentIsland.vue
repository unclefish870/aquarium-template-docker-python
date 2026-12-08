<script setup lang="ts">
// The consent page of an MCP client (UI-03, MCP-05, SEC-09, block `external-access`): which client asks to work in
// the user's name, the host it sends the user back to, large, and where the client came from; the role it gets
// (within the user's own, never admin, with what stays closed from outside) and when it expires, 90 days
// preselected. "Allow" creates an access in the user's name, so it asks for the signed-in user's password first unless
// the user confirmed it a few minutes ago; then the page sends a real form to `/o/authorize/`, and Django sends the
// browser back to the client with a code. "Deny" sends the client `access_denied`. Django decides every step.
import { Bot, Check, X } from "@lucide/vue";
import { BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, nextTick, ref, useId } from "vue";
import { csrfToken } from "../api/http";
import { useTexts } from "../texts";
import { failure, islandCalls } from "../islands/calls";
import type { ConsentStart } from "../islands/start";
import WaitAlert from "../islands/WaitAlert.vue";

const props = defineProps<{ start: ConsentStart }>();

const { t } = useTexts();
const id = useId();
const calls = islandCalls(props.start.csrf_cookie);

/** The choices of the expiry, in days or never. */
const EXPIRIES = [30, 90, 365, "never"] as const;
// A confirmation counts a little shorter here than on the server, so that the form never arrives just too late.
const MARGIN_MS = 30_000;

const role = ref(props.start.roles[0]?.name ?? "");
const expiry = ref<(typeof EXPIRIES)[number]>(EXPIRIES.find((days) => days === props.start.days) ?? 90);
const password = ref("");
const asking = ref(false);
const wrong = ref<string | null>(null);
const message = ref<string | null>(null);
// The throttle's wait; a new wait counts down anew (`turns`).
const wait = ref<number | null>(null);
const turns = ref(0);
const locked = ref(false);
const busy = ref(false);
const allow = ref(false);
const form = ref<HTMLFormElement | null>(null);
const csrf = ref("");
const confirmedUntil = props.start.confirmed
  ? Date.now() + props.start.confirmation_minutes * 60_000 - MARGIN_MS
  : 0;

const roles = computed(() => props.start.roles.map((one) => ({ value: one.name, text: one.name })));
const strong = computed(() => props.start.roles.some((one) => one.name === role.value && one.admin_level));
const expiries = computed(() =>
  EXPIRIES.map((value) => ({
    value,
    text: value === "never" ? t("web.consent.never") : t("web.consent.days", { count: value }),
  })),
);

/** Sends the real form, which Django answers with the way back to the client. */
async function send(allowed: boolean): Promise<void> {
  allow.value = allowed;
  csrf.value = csrfToken(props.start.csrf_cookie);
  busy.value = true;
  await nextTick(); // the hidden fields carry the choice
  form.value?.submit();
}

async function allowIt(): Promise<void> {
  if (Date.now() < confirmedUntil) {
    await send(true);
    return;
  }
  if (!asking.value) {
    asking.value = true;
    await nextTick();
    document.getElementById(`${id}-password`)?.focus();
    return;
  }
  busy.value = true;
  wrong.value = message.value = null;
  wait.value = null;
  try {
    await calls.confirm({ password: password.value });
  } catch (error) {
    busy.value = false;
    const found = failure(error, t);
    if (found.kind === "wait") {
      wait.value = found.seconds;
      turns.value += 1;
      locked.value = true;
    } else if (found.argument === "password") {
      wrong.value = found.message;
    } else {
      message.value = found.message;
    }
    return;
  }
  await send(true);
}
</script>

<template>
  <div class="card card-md">
    <div class="card-body vstack gap-3">
      <h1 class="h3 text-center mb-0">
        <Bot class="icon" aria-hidden="true" /> {{ t("web.consent.title") }}
      </h1>
      <p class="mb-0">
        {{ t("web.consent.asks", { client: start.client, program: start.program, user: start.user }) }}
      </p>
      <p class="mb-0" data-consent-resource>
        {{ t("web.consent.at", { address: start.resource }) }}
      </p>
      <div>
        <p class="mb-1">
          {{ t("web.consent.back_to") }}
        </p>
        <p class="h2 mb-1 consent-host" data-consent-host>
          {{ start.host }}
        </p>
        <p class="text-secondary mb-0">
          {{ t("web.consent.only_yours") }}
        </p>
      </div>
      <p class="text-secondary mb-0">
        {{ start.origin === null ? t("web.consent.registered") : t("web.consent.listed", { origin: start.origin }) }}
      </p>
      <div v-if="start.replaces !== null" class="alert alert-info mb-0" role="status">
        {{ t("web.consent.replaces", { access: start.replaces }) }}
      </div>
      <div v-if="start.roles.length === 0" class="alert alert-warning mb-0" role="alert">
        {{ t("web.consent.no_role") }}
      </div>
      <template v-else>
        <BFormGroup
          :label="t('web.consent.role')"
          :label-for="`${id}-role`"
          :description="t('web.consent.role_help')"
          class="mb-0"
        >
          <BFormSelect :id="`${id}-role`" v-model="role" :options="roles" />
        </BFormGroup>
        <div :class="['alert', 'mb-0', strong ? 'alert-warning' : 'alert-info']" role="status">
          {{ strong ? t("web.consent.admin_level") : t("web.consent.closed") }}
        </div>
        <BFormGroup :label="t('web.consent.expiry')" :label-for="`${id}-expiry`" class="mb-0">
          <BFormSelect :id="`${id}-expiry`" v-model="expiry" :options="expiries" />
        </BFormGroup>
      </template>
      <div v-if="message !== null" class="alert alert-danger mb-0" role="alert">
        {{ message }}
      </div>
      <WaitAlert
        v-if="wait !== null"
        :key="turns"
        :seconds="wait"
        @over="locked = false"
      />
      <form class="vstack gap-3" novalidate @submit.prevent="allowIt">
        <BFormGroup
          v-if="asking"
          :label="t('web.consent.password')"
          :label-for="`${id}-password`"
          :description="t('web.consent.password_help')"
          :invalid-feedback="wrong ?? undefined"
          :state="wrong === null ? null : false"
          class="mb-0"
        >
          <BFormInput
            :id="`${id}-password`"
            v-model="password"
            type="password"
            autocomplete="current-password"
            required
            :state="wrong === null ? null : false"
          />
        </BFormGroup>
        <div class="btn-list">
          <BButton type="submit" variant="primary" :disabled="busy || locked || start.roles.length === 0">
            <Check class="icon" aria-hidden="true" /> {{ asking ? t("web.consent.confirm") : t("web.consent.allow") }}
          </BButton>
          <BButton variant="outline-secondary" :disabled="busy" @click="send(false)">
            <X class="icon" aria-hidden="true" /> {{ t("web.consent.deny") }}
          </BButton>
        </div>
      </form>
      <form
        ref="form"
        method="post"
        :action="start.action"
        hidden
      >
        <input type="hidden" name="csrfmiddlewaretoken" :value="csrf">
        <input
          v-for="(value, name) in start.form"
          :key="name"
          type="hidden"
          :name="name"
          :value="value"
        >
        <input type="hidden" name="scope" :value="role">
        <input
          v-if="allow"
          type="hidden"
          name="allow"
          value="true"
        >
        <input
          v-if="expiry === 'never'"
          type="hidden"
          name="never"
          value="true"
        >
        <input
          v-else
          type="hidden"
          name="days"
          :value="expiry"
        >
      </form>
    </div>
  </div>
</template>
