<script setup lang="ts">
// The dialog that shows a new access's token, or a client's ID and secret, once and never again (SEC-09, block
// `external-access`). Neither Escape, the backdrop nor a close button ends it; only "Close" after the box that says
// the values were kept, so that nobody loses them with a stray click.
import { BButton, BModal } from "bootstrap-vue-next";
import { ref, watch } from "vue";
import type { AccessReport } from "../api/generated";
import { useTexts } from "../texts";
import SecretValues from "./SecretValues.vue";

const props = defineProps<{ report: AccessReport | null }>();
const emit = defineEmits<{ close: [] }>();

const { t } = useTexts();
const saved = ref(false);
watch(
  () => props.report,
  () => {
    saved.value = false;
  },
);
</script>

<template>
  <BModal
    :model-value="report !== null"
    :title="report === null ? '' : t('vue.accesses.created_title', { access: report.access.name })"
    centered
    no-close-on-backdrop
    no-close-on-esc
    no-header-close
  >
    <SecretValues v-if="report !== null" v-model:saved="saved" :report="report" />
    <template #footer>
      <BButton variant="primary" :disabled="!saved" @click="emit('close')">
        {{ t("vue.feedback.close") }}
      </BButton>
    </template>
  </BModal>
</template>
