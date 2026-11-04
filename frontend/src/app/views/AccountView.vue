<script setup lang="ts">
// The own account (UI-08, SEC-09), for everyone: a new password after the current one, with its strength while one
// types; the preferences theme and language, each the account's own choice or inherited from its role or the
// program, with the way back to the inherited one, and the message of a change offers to undo it; two-factor sign-in
// (block two-factor). A change of preferences reaches the other tabs at once (tabs.ts). Other browsers signed in
// to the account are signed out by a new password, this one stays.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, reactive, ref, useId } from "vue";
import {
  confirmation,
  editPassword,
  editPreference,
  editPreferenceRead,
  type EditPreferenceInput,
  keys,
  type PreferencesReport,
} from "../../api/generated";
import { ApiError } from "../../api/http";
import PasswordStrength from "../../components/PasswordStrength.vue";
import TwoFactorCard from "../../two-factor/TwoFactorCard.vue"; // aquarium:block two-factor
import PageHeader from "../frame/PageHeader.vue";
import { problem, useFeedback } from "../feedback";
import { readAgain } from "../polling";
import { sessionQuery, useTexts } from "../session";
import { definitionQuery } from "../settings";
import { tellTabs } from "../tabs";

type Preference = "theme" | "language";

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const definition = useQuery(definitionQuery);
const chosen = useQuery({
  key: keys.editPreferenceRead({}),
  query: ({ signal }) => editPreferenceRead({}, { signal }),
});
const account = computed(() => session.data.value?.account);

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
  await readAgain(cache, keys.editPreferenceRead({}), keys.session(), keys.texts());
  tellTabs({ kind: "preferences" });
}

async function prefer(change: EditPreferenceInput): Promise<void> {
  busy.value = true;
  // What was the account's own before the change: the undo sets that value again, or inherits again.
  const ownBefore = chosen.data.value?.own ?? [];
  try {
    const report: PreferencesReport = await editPreference(change);
    const before = report.before;
    if (report.changed) {
      const undo = before === null ? undefined : () => takeBack(touched(change), ownBefore, before);
      feedback.notify(t("vue.account.preferences_saved"), "success", undo);
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await reread();
  }
}

/** The preferences a change sets or lets inherit. */
function touched(change: EditPreferenceInput): Preference[] {
  const named: Preference[] = (["theme", "language"] as const).filter((name) => change[name] !== undefined);
  return change.inherit === undefined ? named : [...named, change.inherit];
}

/** Undoes a change of preferences, one call per preference, as `edit preference` takes them. */
async function takeBack(
  preferences: Preference[],
  ownBefore: readonly string[],
  before: NonNullable<PreferencesReport["before"]>,
): Promise<string> {
  try {
    for (const preference of preferences) {
      await editPreference(
        ownBefore.includes(preference) ? { [preference]: before[preference] } : { inherit: preference },
      );
    }
  } finally {
    await reread();
  }
  return t("vue.account.preferences_undone");
}

const own = (preference: Preference) => chosen.data.value?.own.includes(preference) === true;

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
              { name: 'theme' as const, label: t('settings.label.ui.theme'), options: themes },
              { name: 'language' as const, label: t('settings.label.ui.language'), options: languages },
            ]"
            :key="item.name"
            :label="item.label"
            :label-for="`${id}-${item.name}`"
            :description="own(item.name) ? t('accounts.own') : t('accounts.inherited')"
            class="mb-0"
          >
            <div class="d-flex flex-wrap gap-2">
              <BFormSelect
                :id="`${id}-${item.name}`"
                :model-value="chosen.data.value?.[item.name]"
                :options="item.options"
                :disabled="busy || chosen.data.value === undefined"
                class="flex-grow-1"
                @update:model-value="prefer({ [item.name]: String($event) })"
              />
              <BButton
                v-if="own(item.name)"
                variant="outline-secondary"
                :disabled="busy"
                @click="prefer({ inherit: item.name })"
              >
                {{ t("vue.settings.to_inherited") }}
              </BButton>
            </div>
          </BFormGroup>
        </div>
      </section>
      <!-- aquarium:begin block two-factor -->
      <TwoFactorCard
        v-if="account && account.two_factor !== null"
        :enabled="account.two_factor"
        @changed="refreshSession"
      />
      <!-- aquarium:end block two-factor -->
    </div>
  </div>
</template>
