<script setup lang="ts">
// The help with `?` (STK-02): every keyboard shortcut of shortcuts.ts with what it does.
import { BModal } from "bootstrap-vue-next";
import { useTexts } from "./session";
import { SHORTCUTS } from "./shortcuts";

const open = defineModel<boolean>({ required: true });

const { t } = useTexts();
</script>

<template>
  <BModal
    v-model="open"
    :title="t('vue.keys.title')"
    :header-close-label="t('vue.feedback.close')"
    no-footer
  >
    <dl class="row mb-0">
      <template v-for="(shortcut, name) in SHORTCUTS" :key="name">
        <dt class="col-4">
          <template v-for="(key, index) in shortcut.keys" :key="key">
            <template v-if="index > 0">
              +
            </template>
            <kbd>{{ key }}</kbd>
          </template>
        </dt>
        <dd class="col-8">
          {{ t(shortcut.text) }}
        </dd>
      </template>
    </dl>
  </BModal>
</template>
