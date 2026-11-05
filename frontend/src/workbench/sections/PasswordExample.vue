<script setup lang="ts">
// The strength of a new password while one types (zxcvbn-ts, loaded on use): a hint only; the server's rules decide.
import { BFormInput } from "bootstrap-vue-next";
import { ref, useId } from "vue";
import PasswordStrength from "../../components/PasswordStrength.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const id = useId();
const password = ref("");
</script>

<template>
  <div>
    <label class="form-label" :for="`${id}-password`">{{ t("vue.workbench.sample.password") }}</label>
    <BFormInput
      :id="`${id}-password`"
      v-model="password"
      type="password"
      autocomplete="new-password"
      :aria-describedby="`${id}-strength`"
    />
    <PasswordStrength :id="`${id}-strength`" :password="password" :words="['aquarium']" />
  </div>
</template>
