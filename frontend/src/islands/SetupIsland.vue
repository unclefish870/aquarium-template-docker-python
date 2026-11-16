<script setup lang="ts">
// The setup of the first account, an administrator (UI-03, PLN-05), as the program's setting allows: with the one-time
// code from the container log step by step, the code first; on the first visit at once; or only in a terminal, which
// the page then names. While the password is typed, the server's password rules say what it still lacks and the
// strength shows, as on the account page. When backups lie in /data/backups, a backup can be restored instead
// (BAK-04); the page then follows the restore and opens the sign-in once the backup's accounts are there. A new
// installation has a new signing key: a backup another key signed shows that key's fingerprint, and a check box
// confirms it (BAK-03). A backup from elsewhere is uploaded on the page (module `transfer`), with the one-time code
// in each request, and restored the same way: its preview names another key's fingerprint, which is confirmed first.
// Of a backup with an external database only /config comes back when none is set up here; the page says so first.
import { ArchiveRestore, Check, KeyRound, UserPlus, X } from "@lucide/vue";
import { BButton, BFormCheckbox, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, nextTick, onScopeDispose, reactive, ref, useId, watch } from "vue";
import { address, PAGES } from "../api/base";
import PasswordStrength from "../components/PasswordStrength.vue";
import StepsBar from "../components/StepsBar.vue";
import { useTexts } from "../texts";
import UploadZone from "../transfer/UploadZone.vue";
import { browser } from "./browser";
import { type Failure, failure, islandCalls } from "./calls";
import type { SetupStart } from "./start";
import WaitAlert from "./WaitAlert.vue";

const props = defineProps<{ start: SetupStart }>();

const { t } = useTexts();
const id = useId();
const calls = islandCalls(props.start.csrf_cookie);
// How long the rules wait after a keystroke before they ask, and how often a restore is asked about.
const CHECK_DELAY = 400;
const RESTORE_POLL = 2000;
const LOGIN = address(PAGES.login);

type Step = "code" | "account" | "restoring";
const step = ref<Step>(props.start.mode === "code" ? "code" : "account");
const form = reactive({
  code: "",
  username: "",
  password: "",
  repeat: "",
  backup: props.start.backups[0] ?? "",
  confirmed: false,
});
// The fingerprint of the chosen backup's key when it is not this installation's; a new choice asks again.
const otherKey = computed(() => props.start.other_keys[form.backup]);
watch(
  () => form.backup,
  () => {
    form.confirmed = false;
  },
);
// The chosen backup holds an external database, but none is set up here: only /config comes back.
const withoutDatabase = computed(() => props.start.without_database.includes(form.backup));
const wrong = reactive<{ code?: string; username?: string; password?: string; repeat?: string }>({});
const message = ref<string | null>(null);
const wait = ref<{ seconds: number; turn: number } | null>(null);
const locked = ref(false);
const busy = ref(false);
const job = ref<number | null>(null);

// --- The password rules while it is typed ---------------------------------------------------------------------------
const problems = ref<string[] | null>(null);
let checking: ReturnType<typeof setTimeout> | undefined;
watch(
  () => [form.username, form.password],
  () => {
    clearTimeout(checking);
    if (form.password === "") {
      problems.value = null;
      return;
    }
    checking = setTimeout(async () => {
      if (busy.value) {
        return; // the form is on its way: a check after it would find the setup done
      }
      try {
        const answer = await calls.setupCheck({ username: form.username, password: form.password });
        problems.value = answer.problems;
      } catch {
        problems.value = null; // the rules' sentence stays; the server checks again on sending
      }
    }, CHECK_DELAY);
  },
);
const mismatch = computed(() => form.repeat !== "" && form.repeat !== form.password);

// --- Sending ----------------------------------------------------------------------------------------------------------
function clear(): void {
  message.value = null;
  wait.value = null;
  for (const name of ["code", "username", "password", "repeat"] as const) {
    wrong[name] = undefined;
  }
}

async function send(call: () => Promise<void>): Promise<void> {
  busy.value = true;
  clearTimeout(checking); // a check still waiting would come after the account
  clear();
  try {
    await call();
  } catch (error) {
    await refused(failure(error, t));
  }
  busy.value = false;
}

async function refused(found: Failure): Promise<void> {
  if (found.kind === "wait") {
    wait.value = { seconds: found.seconds, turn: (wait.value?.turn ?? 0) + 1 };
    locked.value = true;
  } else if (found.status === 409 && found.argument === null) {
    browser.open(LOGIN); // another browser was quicker: its account signs in
  } else if (found.argument === "code" && step.value !== "code" && props.start.mode === "code") {
    await show("code"); // the code changed with a restart of the container
    wrong.code = found.message;
  } else if (found.argument === "code" || found.argument === "username" || found.argument === "password") {
    wrong[found.argument] = found.message;
  } else {
    message.value = found.message;
  }
}

/** Shows a step with the focus on its first field. */
async function show(next: Step): Promise<void> {
  step.value = next;
  await nextTick();
  document.getElementById(`${id}-${next === "code" ? "code" : "username"}`)?.focus();
}

const code = () => (props.start.mode === "code" ? form.code.trim() : undefined);

const checkCode = () =>
  send(async () => {
    await calls.setupCode({ code: form.code.trim() });
    await show("account");
  });

const create = () =>
  send(async () => {
    if (mismatch.value) {
      wrong.repeat = t("web.password.mismatch");
      return;
    }
    const answer = await calls.setup({ code: code(), username: form.username.trim(), password: form.password });
    browser.open(answer.next);
  });

const restore = () =>
  send(async () => {
    const signed = otherKey.value === undefined ? {} : { signed_by: otherKey.value };
    const kept = withoutDatabase.value ? { internal_only: true } : {};
    const queued = await calls.setupRestore({ code: code(), backup: form.backup, ...signed, ...kept });
    follow(queued.job);
  });

// The upload of a backup sends the one-time code with each piece; once complete, the backup restores by its upload.
const setupCode = (): Record<string, string> => {
  const given = code();
  return given === undefined ? {} : { "Aquarium-Setup-Code": given };
};

// An uploaded backup that another key signed waits for its fingerprint to be confirmed, and one of which only /config
// comes back for a yes to that; any other restores at once.
const uploaded = ref<{ upload: string; signedBy: string | null; internalOnly: boolean } | null>(null);
const uploadConfirmed = ref(false);

const restoreUploaded = (_result: Record<string, string>, upload: string) =>
  send(async () => {
    const preview = await calls.setupPreview({ code: code(), upload });
    if (preview.signed_by === null && !preview.internal_only) {
      await restoreUpload(upload);
      return;
    }
    uploadConfirmed.value = false;
    uploaded.value = { upload, signedBy: preview.signed_by, internalOnly: preview.internal_only };
  });

const restoreConfirmed = () =>
  send(async () => {
    if (uploaded.value !== null) {
      await restoreUpload(uploaded.value.upload, uploaded.value.signedBy, uploaded.value.internalOnly);
    }
  });

async function restoreUpload(upload: string, signedBy: string | null = null, internalOnly = false): Promise<void> {
  const signed = signedBy === null ? {} : { signed_by: signedBy };
  const kept = internalOnly ? { internal_only: true } : {};
  const queued = await calls.setupRestore({ code: code(), upload, ...signed, ...kept });
  follow(queued.job);
}

// --- A restore that runs ----------------------------------------------------------------------------------------------
let polling: ReturnType<typeof setTimeout> | undefined;

/** Follows the restore: the address keeps its job, so that a reload follows it too. */
function follow(queued: number): void {
  job.value = queued;
  step.value = "restoring";
  history.replaceState(null, "", `?job=${queued}`);
  polling = setTimeout(ask, RESTORE_POLL);
}

async function ask(): Promise<void> {
  if (job.value === null) {
    return;
  }
  try {
    const state = await calls.setupRestored(job.value);
    if (state.state === "done") {
      browser.open(LOGIN);
      return;
    }
    if (state.state === "failed") {
      job.value = null;
      history.replaceState(null, "", window.location.pathname);
      message.value = state.error;
      await show(props.start.mode === "code" && form.code === "" ? "code" : "account");
      return;
    }
  } catch {
    // During the restore every call answers 503; it is asked again.
  }
  polling = setTimeout(ask, RESTORE_POLL);
}

if (props.start.job !== null) {
  follow(props.start.job);
}
onScopeDispose(() => {
  clearTimeout(polling);
  clearTimeout(checking);
});

const steps = computed(() => [t("web.setup.code"), t("web.django.setup.step_account")]);
const command = (words: string) => `docker exec -it <container> ${props.start.program} ${words}`;
</script>

<template>
  <div class="card card-md">
    <div class="card-body">
      <h1 class="h3 text-center mb-4">
        {{ t("web.django.setup.title") }}
      </h1>
      <template v-if="start.mode === 'terminal'">
        <p>{{ t("web.django.setup.terminal") }}</p>
        <pre class="command mb-0"><code>{{ command("new user <name> --role admin") }}</code></pre>
        <template v-if="start.backups.length > 0">
          <p class="mt-3">
            {{ t("web.django.setup.terminal_restore") }}
          </p>
          <pre class="command mb-0"><code>{{ command(`restore ${start.backups[0]}`) }}</code></pre>
        </template>
      </template>
      <p v-else-if="step === 'restoring'" class="mb-0" role="status">
        {{ t("web.django.setup.restoring", { job: String(job) }) }}
      </p>
      <template v-else>
        <StepsBar
          v-if="start.mode === 'code'"
          class="mb-4"
          :steps="steps"
          :current="step === 'code' ? 0 : 1"
          :label="t('web.django.setup.steps')"
        />
        <div v-if="message !== null" class="alert alert-danger mb-3" role="alert">
          {{ message }}
        </div>
        <WaitAlert
          v-if="wait !== null"
          :key="wait.turn"
          class="mb-3"
          :seconds="wait.seconds"
          @over="locked = false"
        />
        <form v-if="step === 'code'" class="vstack gap-3" @submit.prevent="checkCode">
          <p class="mb-0">
            {{ t("web.django.setup.intro_code") }}
          </p>
          <BFormGroup
            :label="t('web.setup.code')"
            :label-for="`${id}-code`"
            :invalid-feedback="wrong.code"
            :state="wrong.code ? false : null"
            class="mb-0"
          >
            <BFormInput
              :id="`${id}-code`"
              v-model="form.code"
              autocomplete="one-time-code"
              autocapitalize="characters"
              spellcheck="false"
              required
              :state="wrong.code ? false : null"
            />
          </BFormGroup>
          <BButton type="submit" variant="primary" :disabled="busy || locked">
            <KeyRound class="icon" aria-hidden="true" /> {{ t("web.setup.check_code") }}
          </BButton>
        </form>
        <template v-else>
          <form class="vstack gap-3" @submit.prevent="create">
            <p class="mb-0">
              {{ start.mode === "code" ? t("web.setup.code_right") : t("web.django.setup.intro_first_visit") }}
            </p>
            <BFormGroup
              :label="t('web.django.login.username')"
              :label-for="`${id}-username`"
              :invalid-feedback="wrong.username"
              :state="wrong.username ? false : null"
              class="mb-0"
            >
              <BFormInput
                :id="`${id}-username`"
                v-model="form.username"
                autocomplete="username"
                autocapitalize="none"
                required
                :state="wrong.username ? false : null"
              />
            </BFormGroup>
            <BFormGroup
              :label="t('web.password.new')"
              :label-for="`${id}-password`"
              :invalid-feedback="wrong.password"
              :state="wrong.password ? false : null"
              class="mb-0"
            >
              <BFormInput
                :id="`${id}-password`"
                v-model="form.password"
                type="password"
                autocomplete="new-password"
                required
                :state="wrong.password ? false : null"
                :aria-describedby="`${id}-rules ${id}-strength`"
              />
              <PasswordStrength
                :id="`${id}-strength`"
                :password="form.password"
                :words="[form.username, start.program]"
              />
            </BFormGroup>
            <BFormGroup
              :label="t('web.password.repeat')"
              :label-for="`${id}-repeat`"
              :invalid-feedback="wrong.repeat"
              :state="wrong.repeat ? false : null"
              class="mb-0"
            >
              <BFormInput
                :id="`${id}-repeat`"
                v-model="form.repeat"
                type="password"
                autocomplete="new-password"
                required
                :state="wrong.repeat ? false : null"
                :aria-describedby="`${id}-rules`"
              />
            </BFormGroup>
            <div :id="`${id}-rules`" class="form-text mt-0" aria-live="polite">
              <p class="mb-1">
                {{ t("web.django.password.rules", { minimum: start.minimum }) }}
              </p>
              <ul v-if="problems !== null" class="list-unstyled mb-0">
                <li v-for="problem in problems" :key="problem">
                  <X class="icon" aria-hidden="true" /> {{ problem }}
                </li>
                <li v-if="problems.length === 0">
                  <Check class="icon" aria-hidden="true" /> {{ t("web.password.rules_met") }}
                </li>
                <li v-if="mismatch">
                  <X class="icon" aria-hidden="true" /> {{ t("web.password.mismatch") }}
                </li>
              </ul>
            </div>
            <BButton type="submit" variant="primary" :disabled="busy || locked">
              <UserPlus class="icon" aria-hidden="true" /> {{ t("web.django.setup.submit") }}
            </BButton>
          </form>
          <template v-if="start.backups.length > 0">
            <div class="hr-text">
              {{ t("web.or") }}
            </div>
            <form class="vstack gap-3" @submit.prevent="restore">
              <h2 class="h6 mb-0">
                {{ t("web.django.setup.restore_title") }}
              </h2>
              <p class="mb-0">
                {{ t("web.django.setup.restore_intro") }}
              </p>
              <BFormGroup :label="t('web.django.setup.restore_backup')" :label-for="`${id}-backup`" class="mb-0">
                <BFormSelect
                  :id="`${id}-backup`"
                  v-model="form.backup"
                  :options="start.backups"
                  required
                />
              </BFormGroup>
              <p v-if="withoutDatabase" class="mb-0">
                {{ t("web.django.setup.restore_without_database") }}
              </p>
              <template v-if="otherKey">
                <p class="mb-0">
                  {{ t("web.django.setup.restore_other_key") }}
                </p>
                <code>{{ otherKey }}</code>
                <BFormCheckbox v-model="form.confirmed" required>
                  {{ t("web.django.setup.restore_confirm_key") }}
                </BFormCheckbox>
              </template>
              <BButton type="submit" variant="secondary" :disabled="busy || locked || (otherKey !== undefined && !form.confirmed)">
                <ArchiveRestore class="icon" aria-hidden="true" /> {{ t("web.django.setup.restore_submit") }}
              </BButton>
            </form>
          </template>
          <div class="hr-text">
            {{ t("web.or") }}
          </div>
          <section class="vstack gap-3">
            <h2 class="h6 mb-0">
              {{ t("web.django.setup.upload_title") }}
            </h2>
            <p class="mb-0">
              {{ t("web.django.setup.upload_intro") }}
            </p>
            <form v-if="uploaded !== null" class="vstack gap-3" @submit.prevent="restoreConfirmed">
              <p v-if="uploaded.internalOnly" class="mb-0">
                {{ t("web.django.setup.restore_without_database") }}
              </p>
              <template v-if="uploaded.signedBy !== null">
                <p class="mb-0">
                  {{ t("web.django.setup.restore_other_key") }}
                </p>
                <code>{{ uploaded.signedBy }}</code>
                <BFormCheckbox v-model="uploadConfirmed" required>
                  {{ t("web.django.setup.restore_confirm_key") }}
                </BFormCheckbox>
              </template>
              <BButton
                type="submit"
                variant="secondary"
                :disabled="busy || locked || (uploaded.signedBy !== null && !uploadConfirmed)"
              >
                <ArchiveRestore class="icon" aria-hidden="true" /> {{ t("web.django.setup.restore_submit") }}
              </BButton>
            </form>
            <UploadZone
              v-else
              purpose="backup"
              :csrf-cookie="start.csrf_cookie"
              endpoint="/api/v1/setup/uploads"
              :headers="setupCode"
              :label="t('web.django.setup.upload_label')"
              accept=".gz,.enc"
              :disabled="busy || locked"
              @done="restoreUploaded"
            />
          </section>
        </template>
      </template>
    </div>
  </div>
</template>
