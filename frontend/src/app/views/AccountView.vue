<script setup lang="ts">
// The signed-in user's account (UI-08, SEC-09), for everyone: a new password after the current one, with its strength
// while one types; the preferences theme and language, each the account's own choice or inherited from its role or the
// program, with the way back to the inherited one, and the message of a change offers to undo it; they are the
// account's settings, shown and changed with `set <key> --user <itself>` at the version they were read at (UI-08,
// FMT-07); two-factor sign-in (block two-factor); the way to the signed-in user's accesses from outside (block
// external-access) and to what they stored to sign in elsewhere (block user-secrets); the tones, speech and notifications for the account's jobs (block feedback); the preferences as a
// JSON document to take elsewhere, downloaded and never kept, and one uploaded to import after a dry run (FMT-07,
// module `transfer`). A change of preferences reaches the other tabs at once (tabs.ts). Other browsers signed in to the
// account are signed out by a new password, this one stays.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, reactive, ref, useId } from "vue";
import {
  CSRF_COOKIE,
  commands,
  confirmation,
  editPassword,
  exportPreference,
  importPreference,
  keys,
  set,
  setRead,
} from "../../api/generated";
import { ApiError } from "../../api/http";
import PasswordStrength from "../../components/PasswordStrength.vue";
import CuesCard from "../../feedback/CuesCard.vue"; // aquarium:block feedback
import AccessesCard from "../../outside/AccessesCard.vue"; // aquarium:block external-access
import UploadZone from "../../transfer/UploadZone.vue";
import { saveDownload } from "../../transfer/upload";
import TwoFactorCard from "../../two-factor/TwoFactorCard.vue"; // aquarium:block two-factor
import UserSecretsCard from "../../user-secrets/UserSecretsCard.vue"; // aquarium:block user-secrets
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { readAgain } from "../polling";
import { sessionQuery, useTexts } from "../session";
import { definitionQuery, type Entry, importLines, storedHere } from "../settings";
import { tellTabs } from "../tabs";

type Preference = "ui.theme" | "ui.language";

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const definition = useQuery(definitionQuery);
const account = computed(() => session.data.value?.account);
const own = computed(() => ({ user: account.value?.name ?? "" }));
const chosen = useQuery({
  key: () => keys.setRead(own.value),
  query: ({ signal }) => setRead(own.value, { signal }),
  enabled: () => account.value !== undefined,
});
const entryOf = (key: Preference): Entry | undefined =>
  chosen.data.value?.entries.find((entry) => entry.key === key);

// The password: the current one confirms the account (SEC-09), then the new one replaces it.
const password = reactive({ current: "", next: "", repeat: "" });
const wrong = reactive<{ current?: string; next?: string; repeat?: string }>({});
const busy = ref(false);

async function changePassword(): Promise<void> {
  for (const name of ["current", "next", "repeat"] as const) {
    wrong[name] = password[name] === "" ? t("vue.form.required") : undefined;
  }
  if (wrong.repeat === undefined && password.next !== password.repeat) {
    wrong.repeat = t("web.password.mismatch");
  }
  if (wrong.current ?? wrong.next ?? wrong.repeat) {
    return;
  }
  busy.value = true;
  try {
    await confirmation({ password: password.current });
  } catch (error) {
    wrong.current = problem(error, t);
    busy.value = false;
    return;
  }
  try {
    await editPassword({ password: password.next });
    Object.assign(password, { current: "", next: "", repeat: "" });
    feedback.notify(t("web.django.password.saved"));
  } catch (error) {
    const own = error instanceof ApiError && error.report?.argument === "password";
    if (own) {
      wrong.next = problem(error, t);
    } else {
      feedback.notify(problem(error, t), "danger");
    }
  } finally {
    busy.value = false;
  }
}

// The preferences, with the choices of the settings definition.
function choices(key: string): string[] {
  const all = definition.data.value?.groups.flatMap((group) => group.settings) ?? [];
  return all.find((setting) => setting.key === key)?.choices ?? [];
}
const themes = computed(() =>
  choices("ui.theme").map((value) => ({ value, text: t(`accounts.themes.${value}`) })),
);
const languages = computed(() =>
  choices("ui.language").map((value) => ({ value, text: t(`vue.account.languages.${value}`) })),
);

async function reread(): Promise<void> {
  await readAgain(cache, ["api", "set_read"], keys.session(), keys.texts());
  tellTabs({ kind: "preferences" });
}

/** Stores the account's own choice, or with `null` removes it, so that its role's or the program's applies. */
async function prefer(key: Preference, value: string | null): Promise<void> {
  busy.value = true;
  try {
    const report = await set(
      { key, ...(value === null ? { reset: true } : { value }), ...own.value },
      { ifMatch: chosen.data.value?.version },
    );
    const before = report.before[0];
    if (report.changed && before !== undefined) {
      const undo = () => takeBack(key, before, report.version);
      feedback.notify(t("vue.account.preferences_saved"), "success", undo);
    }
  } catch (error) {
    const changed = error instanceof ApiError && error.status === 412;
    feedback.notify(changed ? t("vue.form.changed") : problem(error, t), changed ? "warning" : "danger");
  } finally {
    busy.value = false;
    await reread();
  }
}

/** Undoes a change at the version it left: the previous value comes back, or none, so that it inherits again. */
async function takeBack(key: Preference, before: Entry, version: number): Promise<string> {
  try {
    const value = storedHere(before, "user") ? { value: before.value } : { reset: true };
    await set({ key, ...value, ...own.value }, { ifMatch: version });
  } finally {
    await reread();
  }
  return t("vue.account.preferences_undone");
}

const chose = (key: Preference) => entryOf(key)?.source === "user";

// The preferences as a file: an export waits for this account until the browser fetched it (purpose `export`); an
// upload (purpose `preference`) waits likewise until the import took it.
async function exportOwn(): Promise<void> {
  busy.value = true;
  try {
    const report = await exportPreference(own.value);
    if (report.file) {
      saveDownload("export", report.file);
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

async function importOwn(result: Record<string, string>): Promise<void> {
  const name = result.preference;
  if (name === undefined) {
    return;
  }
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.importPreference,
      {
        title: t("vue.account.import_title"),
        question: t("vue.account.import_question", { name }),
        action: t("vue.account.import"),
      },
      (flags) => importPreference({ name, ...own.value, ...flags }),
      (dryRun) => importLines(dryRun, t),
    );
    if (report !== null) {
      feedback.notify(t("vue.account.imported", { values: report.values }));
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await reread();
  }
}

// aquarium:begin block two-factor
const refreshSession = () => readAgain(cache, keys.session());
// aquarium:end block two-factor
</script>

<template>
  <PageHeader :title="t('vue.account.title')" :pretitle="account?.name" />
  <div class="row row-cards">
    <div class="col-lg-6 vstack gap-3">
      <form class="card" novalidate @submit.prevent="changePassword">
        <div class="card-header">
          <h2 class="card-title">
            {{ t("web.password.title") }}
          </h2>
        </div>
        <div class="card-body vstack gap-3">
          <BFormGroup
            :label="t('web.password.current')"
            :label-for="`${id}-current`"
            :invalid-feedback="wrong.current"
            :state="wrong.current ? false : null"
            class="mb-0"
          >
            <BFormInput
              :id="`${id}-current`"
              v-model="password.current"
              type="password"
              autocomplete="current-password"
              :state="wrong.current ? false : null"
            />
          </BFormGroup>
          <BFormGroup
            :label="t('web.password.new')"
            :label-for="`${id}-next`"
            :invalid-feedback="wrong.next"
            :state="wrong.next ? false : null"
            :description="t('vue.account.rules')"
            class="mb-0"
          >
            <BFormInput
              :id="`${id}-next`"
              v-model="password.next"
              type="password"
              autocomplete="new-password"
              :state="wrong.next ? false : null"
              :aria-describedby="`${id}-strength`"
            />
            <PasswordStrength
              :id="`${id}-strength`"
              :password="password.next"
              :words="[account?.name ?? '', session.data.value?.program.name ?? '']"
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
              v-model="password.repeat"
              type="password"
              autocomplete="new-password"
              :state="wrong.repeat ? false : null"
            />
          </BFormGroup>
        </div>
        <div class="card-footer">
          <BButton type="submit" variant="primary" :disabled="busy">
            {{ t("web.password.submit") }}
          </BButton>
        </div>
      </form>
    </div>
    <div class="col-lg-6 vstack gap-3">
      <section class="card">
        <div class="card-header">
          <h2 class="card-title">
            {{ t("vue.account.preferences") }}
          </h2>
        </div>
        <div class="card-body vstack gap-3">
          <BFormGroup
            v-for="item in [
              { key: 'ui.theme' as const, name: 'theme', label: t('settings.label.ui.theme'), options: themes },
              {
                key: 'ui.language' as const,
                name: 'language',
                label: t('settings.label.ui.language'),
                options: languages,
              },
            ]"
            :key="item.key"
            :label="item.label"
            :label-for="`${id}-${item.name}`"
            :description="chose(item.key) ? t('accounts.own') : t('accounts.inherited')"
            class="mb-0"
          >
            <div class="d-flex flex-wrap gap-2">
              <BFormSelect
                :id="`${id}-${item.name}`"
                :model-value="entryOf(item.key)?.value"
                :options="item.options"
                :disabled="busy || chosen.data.value === undefined || item.options.length === 0"
                class="flex-grow-1"
                @update:model-value="prefer(item.key, String($event))"
              />
              <BButton
                v-if="chose(item.key)"
                variant="outline-secondary"
                :disabled="busy"
                @click="prefer(item.key, null)"
              >
                {{ t("vue.settings.to_inherited") }}
              </BButton>
            </div>
          </BFormGroup>
        </div>
      </section>
      <section class="card">
        <div class="card-header">
          <h2 class="card-title">
            {{ t("vue.account.file") }}
          </h2>
        </div>
        <div class="card-body vstack gap-3">
          <p class="mb-0">
            {{ t("vue.account.file_help") }}
          </p>
          <div>
            <BButton variant="outline-primary" :disabled="busy || account === undefined" @click="exportOwn">
              {{ t("vue.account.export") }}
            </BButton>
          </div>
          <UploadZone
            purpose="preference"
            :csrf-cookie="CSRF_COOKIE"
            :label="t('vue.account.upload')"
            :hint="t('vue.account.upload_hint')"
            accept=".json"
            :disabled="busy || account === undefined"
            @done="importOwn"
          />
        </div>
      </section>
      <!-- aquarium:begin block feedback -->
      <CuesCard />
      <!-- aquarium:end block feedback -->
      <!-- aquarium:begin block two-factor -->
      <TwoFactorCard
        v-if="account && account.two_factor !== null"
        :enabled="account.two_factor"
        @changed="refreshSession"
      />
      <!-- aquarium:end block two-factor -->
      <!-- aquarium:begin block user-secrets -->
      <UserSecretsCard />
      <!-- aquarium:end block user-secrets -->
      <!-- aquarium:begin block external-access -->
      <AccessesCard />
      <!-- aquarium:end block external-access -->
    </div>
  </div>
</template>
