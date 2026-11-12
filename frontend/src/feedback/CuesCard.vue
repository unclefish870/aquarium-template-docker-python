<script setup lang="ts">
// The account's choice of cues (block feedback), on its own page: a tone, spoken words and a notification of the
// system when one of its jobs ended. Each is the account's own setting (`set ui.sounds true --user <itself>`), off by
// default, stored at the version it was read at (UI-08). Turning notifications on asks the browser first; when it
// refuses, nothing is stored and the page says how to allow them. What this browser cannot do is shown switched off
// with the reason. "Try" plays the chosen cues once.
import { useQueryCache } from "@pinia/colada";
import { BButton, BFormCheckbox } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import { set } from "../api/generated";
import { ApiError } from "../api/http";
import { problem, useFeedback } from "../app/feedback";
import { readAgain } from "../app/polling";
import { useTexts } from "../app/session";
import { tellTabs } from "../app/tabs";
import { type Preference, useCuePreferences } from "./cues";
import { allowNotifications, chime, speak, supported } from "./outputs";

const { t, language } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const preferences = useCuePreferences();
const can = supported();
const busy = ref(false);

const switches = computed(() => [
  { key: "ui.sounds" as const, on: preferences.sounds.value, can: can.sounds },
  { key: "ui.speech" as const, on: preferences.speech.value, can: can.speech },
  { key: "ui.notifications" as const, on: preferences.notifications.value, can: can.notifications },
]);

async function choose(key: Preference, on: boolean): Promise<void> {
  busy.value = true;
  try {
    if (key === "ui.notifications" && on && !(await allowNotifications())) {
      feedback.notify(t("vue.cues.not_allowed"), "warning");
      return;
    }
    await set(
      { key, value: String(on), ...preferences.own.value },
      { ifMatch: preferences.chosen.data.value?.version },
    );
    feedback.notify(t("vue.account.preferences_saved"));
  } catch (error) {
    const changed = error instanceof ApiError && error.status === 412;
    feedback.notify(changed ? t("vue.form.changed") : problem(error, t), changed ? "warning" : "danger");
  } finally {
    busy.value = false;
    await readAgain(cache, ["api", "set_read"]);
    tellTabs({ kind: "preferences" });
  }
}

function tryThem(): void {
  if (preferences.sounds.value) {
    chime(true);
  }
  if (preferences.speech.value) {
    speak(t("vue.cues.sample"), language.value);
  }
}
</script>

<template>
  <section class="card">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.cues.title") }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <p class="text-secondary mb-0">
        {{ t("vue.cues.intro") }}
      </p>
      <div v-for="item in switches" :key="item.key">
        <BFormCheckbox
          :model-value="item.on"
          switch
          :disabled="busy || !item.can || preferences.chosen.data.value === undefined"
          @update:model-value="choose(item.key, Boolean($event))"
        >
          {{ t(`settings.label.${item.key}`) }}
        </BFormCheckbox>
        <div class="text-secondary small">
          {{ item.can ? t(`settings.help.${item.key}`) : t("vue.cues.not_supported") }}
        </div>
      </div>
    </div>
    <div class="card-footer">
      <BButton
        variant="outline-secondary"
        :disabled="!preferences.sounds.value && !preferences.speech.value"
        @click="tryThem"
      >
        {{ t("vue.cues.try") }}
      </BButton>
    </div>
  </section>
</template>
