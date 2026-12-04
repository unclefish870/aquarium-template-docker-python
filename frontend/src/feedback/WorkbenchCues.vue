<script setup lang="ts">
// The workbench's section (UI-12). The cues for a job's end (block feedback): what this browser can do, a tone of
// success and of failure, spoken words and a notification of the system (the browser asks first). In the app they
// follow the account's own jobs and its choice (`cues.ts`).
import { BButton } from "bootstrap-vue-next";
import { useTexts } from "../app/session";
import KeyValueGrid from "../components/KeyValueGrid.vue";
import { allowNotifications, chime, notifySystem, speak, supported } from "./outputs";

const { t, language } = useTexts();
const can = supported();
const items = (Object.keys(can) as (keyof typeof can)[]).map((key) => ({
  key,
  label: t(`vue.cues.api.${key}`),
  value: can[key] ? t("vue.workbench.sample.yes") : t("vue.workbench.sample.no"),
}));

async function notifyNow(): Promise<void> {
  if (await allowNotifications()) {
    notifySystem(
      t("vue.workbench.section.cues.title"),
      t("vue.cues.sample"),
      "workbench",
      window.location.href,
      () => undefined,
    );
  }
}
</script>

<template>
  <div class="vstack gap-3">
    <KeyValueGrid :items="items" />
    <div class="btn-list">
      <BButton variant="outline-secondary" :disabled="!can.sounds" @click="chime(true)">
        {{ t("vue.cues.sound_ok") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="!can.sounds" @click="chime(false)">
        {{ t("vue.cues.sound_failed") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="!can.speech" @click="speak(t('vue.cues.sample'), language)">
        {{ t("vue.cues.speak") }}
      </BButton>
      <BButton variant="outline-secondary" :disabled="!can.notifications" @click="notifyNow">
        {{ t("vue.cues.notify") }}
      </BButton>
    </div>
  </div>
</template>
