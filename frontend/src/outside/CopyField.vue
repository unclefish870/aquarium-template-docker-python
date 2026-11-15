<script setup lang="ts">
// One value to take elsewhere, such as a token (block `external-access`): read-only, with a button that
// copies it. Browsers allow the clipboard only on HTTPS and localhost; elsewhere the button selects the value for the
// keyboard, and the line below says which happened, also to a screen reader.
import { Copy } from "@lucide/vue";
import { BButton, BFormGroup, BFormInput, BInputGroup } from "bootstrap-vue-next";
import { ref, useId } from "vue";
import { useTexts } from "../texts";

const props = defineProps<{ label: string; value: string }>();

const { t } = useTexts();
const id = useId();
const said = ref("");

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.value);
    said.value = t("vue.accesses.copied");
  } catch {
    const input = document.getElementById(`${id}-value`);
    if (input instanceof HTMLInputElement) {
      input.focus();
      input.select();
    }
    said.value = t("vue.accesses.selected");
  }
}
</script>

<template>
  <BFormGroup :label="label" :label-for="`${id}-value`" class="mb-0">
    <BInputGroup>
      <BFormInput
        :id="`${id}-value`"
        :model-value="value"
        readonly
        :aria-describedby="`${id}-said`"
      />
      <BButton variant="outline-secondary" @click="copy">
        <Copy class="icon" aria-hidden="true" />
        {{ t("vue.accesses.copy") }}
      </BButton>
    </BInputGroup>
    <div :id="`${id}-said`" class="form-text" aria-live="polite">
      {{ said }}
    </div>
  </BFormGroup>
</template>
