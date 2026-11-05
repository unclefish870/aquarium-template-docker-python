<script setup lang="ts">
// Messages on the page (UI-06, UI-14): the colour repeats what the words say; an error says what failed and what to
// do. Short-lived news goes to a toast instead (the app's feedback).
import { BAlert } from "bootstrap-vue-next";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <div class="vstack gap-2">
    <BAlert :model-value="true" variant="info" class="mb-0">
      {{ t("vue.workbench.sample.message") }}
    </BAlert>
    <BAlert :model-value="true" variant="success" class="mb-0">
      {{ t("vue.workbench.sample.message_ok") }}
    </BAlert>
    <BAlert :model-value="true" variant="warning" class="mb-0">
      {{ t("vue.workbench.sample.message_warning") }}
    </BAlert>
    <BAlert :model-value="true" variant="danger" class="mb-0">
      {{ t("vue.workbench.sample.message_error") }}
    </BAlert>
  </div>
</template>
