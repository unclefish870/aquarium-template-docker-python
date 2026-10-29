<script setup lang="ts">
// The loading state of page content (STK-02): grey lines in the shape of what comes, Bootstrap's placeholders, never
// a spinner. Screen readers hear "loading" once; the lines themselves are hidden from them.
import { BPlaceholder } from "bootstrap-vue-next";
import { useTexts } from "../app/session";

withDefaults(defineProps<{ widths?: readonly number[] }>(), { widths: () => [7, 5] });

const { t } = useTexts();
</script>

<template>
  <div class="placeholder-glow mb-3" aria-busy="true">
    <span class="visually-hidden">{{ t("vue.app.loading") }}</span>
    <BPlaceholder
      v-for="(width, index) in widths"
      :key="index"
      :cols="width"
      class="d-block mb-2"
      aria-hidden="true"
    />
  </div>
</template>
