<script setup lang="ts">
// What went wrong in a form beyond its fields (UI-08): the server's message, or that the record changed in the
// meantime (412), with a button to read it again; the input stays until then.
import { BAlert, BButton } from "bootstrap-vue-next";
import { useTexts } from "../app/session";

defineProps<{ failure: string | null; changed: boolean }>();
const emit = defineEmits<{ reload: [] }>();
const { t } = useTexts();
</script>

<template>
  <BAlert v-if="changed" :model-value="true" variant="warning">
    {{ t("vue.form.changed") }}
    <BButton variant="link" class="p-0 align-baseline" @click="emit('reload')">
      {{ t("vue.app.reload") }}
    </BButton>
  </BAlert>
  <BAlert v-else-if="failure !== null" :model-value="true" variant="danger">
    {{ failure }}
  </BAlert>
</template>
