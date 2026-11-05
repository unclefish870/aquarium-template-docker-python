<script setup lang="ts">
// The theme switch (STK-02, UI-11): light, dark or as the device is set, the account's choice. Here the switch alone,
// on a choice of its own: the account's theme stays as it is.
import { ref } from "vue";
import ThemeSwitch from "../../app/ThemeSwitch.vue";
import type { Theme } from "../../app/theme";

const current = ref<Theme>("system");
</script>

<template>
  <ul class="navbar-nav flex-row">
    <ThemeSwitch :current="current" :busy="false" @choose="(chosen) => (current = chosen)" />
  </ul>
</template>
