<script setup lang="ts">
// The strength of a new password while one types (UI-08): a bar in five steps with a word for it, read out by
// screen readers when it changes. Empty without a password.
import { ref, watch } from "vue";
import { type Strength, strength } from "./password";
import { useTexts } from "../texts";

const props = defineProps<{ password: string; words: readonly string[]; id?: string }>();

const { t } = useTexts();
const score = ref<Strength | null>(null);
const TONES = ["danger", "danger", "warning", "success", "success"] as const;

// A newer password replaces the score of one that is still being checked.
let turn = 0;
watch(
  () => props.password,
  async (password) => {
    const mine = ++turn;
    const found = password === "" ? null : await strength(password, props.words);
    if (mine === turn) {
      score.value = found;
    }
  },
  { immediate: true },
);
</script>

<template>
  <div :id="id" class="password-strength" aria-live="polite">
    <template v-if="score !== null">
      <div class="password-strength-bar" aria-hidden="true">
        <span v-for="step in 5" :key="step" :class="step <= score + 1 ? `bg-${TONES[score]}` : undefined" />
      </div>
      <p class="form-text mb-0">
        {{ t("vue.account.strength", { level: t(`vue.account.strength_${score}`) }) }}
      </p>
    </template>
  </div>
</template>
