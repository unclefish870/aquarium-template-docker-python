<script setup lang="ts">
// The foot of every view (UI-05): the program and its version.
import { useTexts } from "../session";

defineProps<{ program: string; version: string }>();

const { t } = useTexts();
</script>

<template>
  <footer class="footer footer-transparent d-print-none">
    <div class="container-xl">
      {{ program }} · {{ t("web.status.version", { version }) }}
    </div>
  </footer>
</template>
