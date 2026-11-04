<script setup lang="ts">
// What a list or view shows when it has nothing (STK-02): Tabler's empty state with a Lucide icon, a title that says
// what is missing, a line on why or what to do, and the action that fills it. Every empty list shows one, never a
// blank space (UI-05).
import type { Component } from "vue";

defineProps<{ title: string; subtitle?: string; icon?: Component }>();
</script>

<template>
  <div class="empty">
    <div v-if="icon" class="empty-icon">
      <component :is="icon" aria-hidden="true" />
    </div>
    <p class="empty-title">
      {{ title }}
    </p>
    <p v-if="subtitle" class="empty-subtitle text-secondary">
      {{ subtitle }}
    </p>
    <div v-if="$slots.action" class="empty-action">
      <slot name="action" />
    </div>
  </div>
</template>
