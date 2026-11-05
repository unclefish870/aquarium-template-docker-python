<script setup lang="ts">
// Tabs in step (STK-02, UI-05): the app's tabs of one browser tell each other over a BroadcastChannel when one signs
// out or changes a preference. This tab lists what the others said; the button tells them a preference changed, so
// that they read the session again. A tab never hears itself: open the workbench in a second tab to see it.
import { BButton } from "bootstrap-vue-next";
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useTexts } from "../../app/session";
import { CHANNEL, type TabMessage, tellTabs } from "../../app/tabs";

const { t } = useTexts();
const HEARD = {
  "signed-out": "vue.workbench.sample.heard_signed_out",
  preferences: "vue.workbench.sample.heard_preferences",
} as const;
const heard = ref<TabMessage["kind"][]>([]);
let listening: BroadcastChannel | null = null;

onMounted(() => {
  if (typeof BroadcastChannel === "undefined") {
    return;
  }
  listening = new BroadcastChannel(CHANNEL);
  listening.onmessage = (event: MessageEvent<TabMessage>) => {
    heard.value = [event.data.kind, ...heard.value].slice(0, 5);
  };
});
onBeforeUnmount(() => listening?.close());
</script>

<template>
  <div class="vstack gap-3">
    <div>
      <BButton variant="outline-secondary" @click="tellTabs({ kind: 'preferences' })">
        {{ t("vue.workbench.sample.tell") }}
      </BButton>
    </div>
    <ul v-if="heard.length > 0" class="mb-0" aria-live="polite">
      <li v-for="(kind, index) in heard" :key="index">
        {{ t(HEARD[kind]) }}
      </li>
    </ul>
    <p v-else class="text-secondary mb-0" aria-live="polite">
      {{ t("vue.workbench.sample.heard_none") }}
    </p>
  </div>
</template>
