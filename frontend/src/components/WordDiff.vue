<script setup lang="ts">
// A short value before and after, in one line with the removed words struck through and the added ones marked
// (STK-02): a setting, a name, a field of the audit log. jsdiff compares word by word; screen readers hear
// "removed" and "added" before each part. For whole documents, DiffView.
import { diffWordsWithSpace } from "diff";
import { computed } from "vue";
import { useTexts } from "../texts";

const props = defineProps<{ before: string; after: string }>();

const { t } = useTexts();
const parts = computed(() => diffWordsWithSpace(props.before, props.after));
</script>

<template>
  <span class="word-diff">
    <template v-for="(part, index) in parts" :key="index">
      <del v-if="part.removed"><span class="visually-hidden">{{ t("vue.diff.removed") }}</span>{{ part.value }}</del>
      <ins v-else-if="part.added"><span class="visually-hidden">{{ t("vue.diff.added") }}</span>{{ part.value }}</ins>
      <span v-else>{{ part.value }}</span>
    </template>
  </span>
</template>
