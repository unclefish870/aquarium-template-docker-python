<script setup lang="ts">
// The theme switch in the navigation (STK-02): light, dark, or as the device is set. The choice is the account's
// preference on the server (`set ui.theme <theme> --user <itself>`), so it follows the account to every browser; the
// icon shows the current one. The three entries are a choice of one (`menuitemradio`), the current one checked. App.vue stores the
// choice (`useThemeChoice`), which the command palette uses as well.
import { Monitor, Moon, Sun } from "@lucide/vue";
import { BDropdownItemButton, BNavItemDropdown } from "bootstrap-vue-next";
import { computed } from "vue";
import { useTexts } from "./session";
import { THEMES, type Theme } from "./theme";

const props = defineProps<{ current: Theme; busy: boolean }>();
const emit = defineEmits<{ choose: [theme: Theme] }>();

const { t } = useTexts();
const ICONS = { light: Sun, dark: Moon, system: Monitor } as const;
const icon = computed(() => ICONS[props.current]);
</script>

<template>
  <BNavItemDropdown :aria-label="t('vue.theme.title')" end class="theme-switch">
    <template #button-content>
      <component :is="icon" class="icon" aria-hidden="true" />
      <span class="visually-hidden">{{ t("vue.theme.title") }}: {{ t(`accounts.themes.${current}`) }}</span>
    </template>
    <BDropdownItemButton
      v-for="theme in THEMES"
      :key="theme"
      :active="theme === current"
      role="menuitemradio"
      :aria-checked="theme === current"
      :disabled="busy"
      @click="emit('choose', theme)"
    >
      <component :is="ICONS[theme]" class="icon me-2" aria-hidden="true" />
      {{ t(`vue.theme.${theme}`) }}
    </BDropdownItemButton>
  </BNavItemDropdown>
</template>
