<script setup lang="ts">
// Keyboard navigation (STK-02): the command palette with Ctrl+K (⌘K) finds every view and command one may use; ? shows
// every shortcut. Shortcuts are registered in one place (app/shortcuts.ts) and never fire while one types.
import { SHORTCUTS } from "../../app/shortcuts";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <ul class="list-unstyled mb-0 vstack gap-2">
    <li v-for="(shortcut, name) in SHORTCUTS" :key="name">
      <template v-for="(key, index) in shortcut.keys" :key="key">
        <kbd>{{ key }}</kbd><template v-if="index < shortcut.keys.length - 1">
          +
        </template>
      </template>
      {{ t(shortcut.text) }}
    </li>
  </ul>
</template>
