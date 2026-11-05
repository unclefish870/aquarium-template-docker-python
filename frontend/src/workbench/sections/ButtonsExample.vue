<script setup lang="ts">
// Buttons (UI-06): one primary action per view, quiet ones beside it, the dangerous one in the danger colour and only
// behind a confirmation; a Lucide icon in front where it helps, never alone without a name.
import { Check, Trash2 } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <div class="btn-list">
    <BButton variant="primary">
      <Check class="icon" aria-hidden="true" />
      {{ t("vue.workbench.sample.button") }}
    </BButton>
    <BButton variant="outline-secondary">
      {{ t("vue.workbench.sample.quiet") }}
    </BButton>
    <BButton variant="danger">
      <Trash2 class="icon" aria-hidden="true" />
      {{ t("vue.workbench.sample.danger") }}
    </BButton>
    <BButton variant="primary" disabled>
      {{ t("vue.workbench.sample.disabled") }}
    </BButton>
  </div>
</template>
