<script setup lang="ts">
// The steps of a process that runs in order (STK-02): Tabler's steps, for the setup, the setup of two-factor sign-in
// and a restore. The current step is marked for screen readers too (aria-current), the steps before it say they are
// done; numbered, each step shows its number in the dot.
import { useTexts } from "../texts";

defineProps<{
  /** The steps' names, in order. */
  steps: readonly string[];
  /** The index of the current step, from 0; a value past the last step marks every step done. */
  current: number;
  /** What the steps are for, the list's name for screen readers. */
  label: string;
  numbered?: boolean;
  vertical?: boolean;
}>();

const { t } = useTexts();
</script>

<template>
  <ol
    class="steps"
    :class="{ 'steps-counter': numbered, 'steps-vertical': vertical }"
    :aria-label="label"
  >
    <li
      v-for="(step, index) in steps"
      :key="index"
      class="step-item"
      :class="{ active: index === current }"
      :aria-current="index === current ? 'step' : undefined"
    >
      {{ step }}
      <span v-if="index < current" class="visually-hidden">({{ t("vue.steps.done") }})</span>
    </li>
  </ol>
</template>
