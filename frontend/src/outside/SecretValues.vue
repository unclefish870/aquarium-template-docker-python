<script setup lang="ts">
// What a new access is shown with, once (SEC-09, block `external-access`): its token, or a client's ID and secret
// with the address where it gets its tokens, each to copy, and the box that confirms it was kept somewhere safe. The
// dialog of AccessSecret.vue closes only after that box; the workbench draws the same inside a card.
import { BAlert, BFormCheckbox } from "bootstrap-vue-next";
import { computed } from "vue";
import { address } from "../api/base";
import type { AccessReport } from "../api/generated";
import { useTexts } from "../texts";
import { TOKEN_PATH } from "./accesses";
import CopyField from "./CopyField.vue";

const props = defineProps<{ report: AccessReport }>();
const saved = defineModel<boolean>("saved", { required: true });

const { t } = useTexts();
const tokenAddress = computed(() => new URL(address(TOKEN_PATH), window.location.origin).href);
const values = computed(() => {
  const { token, client_id: clientId, secret } = props.report;
  return [
    ...(token === null ? [] : [{ label: t("vue.accesses.token"), value: token }]),
    ...(clientId === null ? [] : [{ label: t("vue.accesses.client_id"), value: clientId }]),
    ...(secret === null ? [] : [{ label: t("vue.accesses.secret"), value: secret }]),
  ];
});
</script>

<template>
  <div class="vstack gap-3">
    <BAlert :model-value="true" variant="warning" class="mb-0">
      {{ t("vue.accesses.once") }}
    </BAlert>
    <CopyField
      v-for="one in values"
      :key="one.label"
      :label="one.label"
      :value="one.value"
    />
    <template v-if="report.access.kind === 'client'">
      <CopyField :label="t('vue.accesses.token_address')" :value="tokenAddress" />
      <p class="text-secondary mb-0">
        {{ t("vue.accesses.client_help") }}
      </p>
    </template>
    <BFormCheckbox v-model="saved">
      {{ t("vue.accesses.saved") }}
    </BFormCheckbox>
  </div>
</template>
