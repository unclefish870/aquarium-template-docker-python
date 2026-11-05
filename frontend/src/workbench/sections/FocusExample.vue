<script setup lang="ts">
// The focus ring (UI-14): every control shows it in the focus colour when the keyboard reaches it, never only a
// change of colour. Tab through the example to see it.
import { BButton, BFormInput } from "bootstrap-vue-next";
import { useId } from "vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const id = useId();
</script>

<template>
  <div class="vstack gap-2">
    <p class="text-secondary mb-0">
      {{ t("vue.workbench.sample.tab") }}
    </p>
    <div class="btn-list">
      <BButton variant="primary">
        {{ t("vue.workbench.sample.button") }}
      </BButton>
      <a href="#focus">{{ t("vue.workbench.sample.link") }}</a>
    </div>
    <label class="form-label mb-0" :for="`${id}-field`">{{ t("vue.workbench.sample.field") }}</label>
    <BFormInput :id="`${id}-field`" />
  </div>
</template>
