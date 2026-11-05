<script setup lang="ts">
// A state in words on a light shade of its colour (StatusBadge), and a dot for a state that goes on (StatusDot); the
// colour only repeats the words (UI-14).
import StatusBadge from "../../components/StatusBadge.vue";
import StatusDot from "../../components/StatusDot.vue";
import type { Tone } from "../../components/tone";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const tones: readonly Tone[] = ["primary", "secondary", "success", "info", "warning", "danger"];
</script>

<template>
  <div class="vstack gap-2">
    <p class="mb-0">
      <StatusBadge
        v-for="tone in tones"
        :key="tone"
        class="me-1"
        :tone="tone"
        :label="t(`vue.workbench.tone.${tone}`)"
      />
    </p>
    <p class="mb-0">
      <StatusBadge
        tone="info"
        :label="t('vue.workbench.sample.running')"
        dot
        pulse
      />
      <span class="ms-3">
        <StatusDot tone="success" :label="t('vue.workbench.sample.online')" />
        {{ t("vue.workbench.sample.online") }}
      </span>
    </p>
  </div>
</template>
