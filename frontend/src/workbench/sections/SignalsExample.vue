<script setup lang="ts">
// Signals outside the page (STK-02): what this browser can do of them, the tab's icon without and with the red dot
// of a failed job, both the program's own files under the CSP, and the badge on the installed app's icon. In the app
// they follow the account's own jobs (`app/signals.ts`); the number in the title shows in this tab while one runs.
import { BButton } from "bootstrap-vue-next";
import { ref } from "vue";
import { useTexts } from "../../app/session";
import { address } from "../../api/base";
import { ALERT_ICON, badge, ICON, supported } from "../../app/signals";
import KeyValueGrid from "../../components/KeyValueGrid.vue";

const { t } = useTexts();
const can = supported();
const shown = ref(0);
const items = (Object.keys(can) as (keyof typeof can)[]).map((key) => ({
  key,
  label: t(`vue.signals.api.${key}`),
  value: can[key] ? t("vue.workbench.sample.yes") : t("vue.workbench.sample.no"),
}));

function count(): void {
  shown.value = (shown.value + 1) % 4;
  badge(shown.value);
}
</script>

<template>
  <div class="vstack gap-3">
    <KeyValueGrid :items="items" />
    <div class="d-flex gap-4 align-items-center">
      <figure class="mb-0 text-center">
        <img
          :src="address(ICON)"
          width="32"
          height="32"
          alt=""
        >
        <figcaption class="text-secondary small">
          {{ t("vue.signals.icon") }}
        </figcaption>
      </figure>
      <figure class="mb-0 text-center">
        <img
          :src="address(ALERT_ICON)"
          width="32"
          height="32"
          alt=""
        >
        <figcaption class="text-secondary small">
          {{ t("vue.signals.icon_alert") }}
        </figcaption>
      </figure>
    </div>
    <div class="btn-list">
      <BButton variant="outline-secondary" :disabled="!can.badge" @click="count">
        {{ t("vue.signals.badge", { count: shown }) }}
      </BButton>
    </div>
  </div>
</template>
