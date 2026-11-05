<script setup lang="ts">
// Lucide, the only icon set (UI-14): an icon beside its words is hidden from screen readers; a button with an icon
// alone names itself with aria-label.
import { Archive, Bell, CalendarClock, Download, Search, Settings, Trash2, Upload } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const icons = [Archive, Bell, CalendarClock, Download, Upload, Search, Settings, Trash2];
</script>

<template>
  <div class="vstack gap-2">
    <p class="mb-0">
      <component
        :is="icon"
        v-for="(icon, index) in icons"
        :key="index"
        class="icon me-2"
        aria-hidden="true"
      />
    </p>
    <div class="btn-list">
      <BButton variant="outline-secondary">
        <Download class="icon" aria-hidden="true" />
        {{ t("vue.workbench.sample.download") }}
      </BButton>
      <BButton variant="outline-secondary" :aria-label="t('vue.workbench.sample.search')">
        <Search class="icon" aria-hidden="true" />
      </BButton>
    </div>
  </div>
</template>
