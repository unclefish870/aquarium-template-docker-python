<script setup lang="ts">
// The bar above every view (UI-05): on a narrow screen the menu button for the views and the program's name; the
// field that opens the command palette (Ctrl+K, ⌘K), on a phone without its words; the theme switch; the account's
// menu with its initials, the own account's page, the page "About" and sign-out, a form to Django's POST /logout with
// the CSRF token it has when the form leaves.
import { Info, LogOut, Menu, Search, UserRound } from "@lucide/vue";
import { BDropdownItem, BDropdownText, BNavItemDropdown } from "bootstrap-vue-next";
import { address, PAGES } from "../../api/base";
import { CSRF_COOKIE } from "../../api/generated";
import { csrfToken, signingOut } from "../../api/http";
import InitialsAvatar from "../../components/InitialsAvatar.vue";
import { useTexts } from "../session";
import { tellTabs } from "../tabs";
import type { Theme } from "../theme";
import ThemeSwitch from "../ThemeSwitch.vue";

defineProps<{ program: string; account: string; theme: Theme; busy: boolean }>();
const emit = defineEmits<{ menu: []; palette: []; choose: [theme: Theme] }>();

const { t } = useTexts();
const logout = address(PAGES.logout);

// Signing in again in another tab gives a new token. The other tabs sign out with this one (tabs.ts); a poll of this
// tab that the sign-out overtakes leaves the way to the form's page (http.ts).
function signOut(event: Event): void {
  const form = event.target as HTMLFormElement;
  (form.elements.namedItem("csrfmiddlewaretoken") as HTMLInputElement).value = csrfToken(CSRF_COOKIE);
  signingOut();
  tellTabs({ kind: "signed-out" });
}
</script>

<template>
  <header class="navbar navbar-expand d-print-none app-header">
    <div class="container-xl">
      <button
        type="button"
        class="btn btn-ghost-secondary btn-icon d-lg-none"
        :aria-label="t('vue.app.menu')"
        @click="emit('menu')"
      >
        <Menu class="icon" aria-hidden="true" />
      </button>
      <RouterLink :to="{ name: 'status' }" class="navbar-brand d-lg-none">
        {{ program }}
      </RouterLink>
      <!-- Its name is its label, shown from small screens on and there for screen readers on a phone; the shortcut
           is in aria-keyshortcuts, not in the name. -->
      <button
        type="button"
        class="btn app-search"
        aria-keyshortcuts="Control+K Meta+K"
        @click="emit('palette')"
      >
        <Search class="icon" aria-hidden="true" />
        <span class="app-search-label">{{ t("vue.palette.open") }}</span>
        <kbd class="d-none d-md-inline-block" aria-hidden="true">Ctrl K</kbd>
      </button>
      <ul class="navbar-nav flex-row ms-auto align-items-center">
        <ThemeSwitch :current="theme" :busy="busy" @choose="(chosen) => emit('choose', chosen)" />
        <BNavItemDropdown end>
          <template #button-content>
            <InitialsAvatar :name="account" />
            <span class="d-none d-md-inline ms-2" aria-hidden="true">{{ account }}</span>
            <span class="visually-hidden">{{ t("vue.app.account", { name: account }) }}</span>
          </template>
          <BDropdownText>{{ t("vue.app.account", { name: account }) }}</BDropdownText>
          <BDropdownItem :to="{ name: 'account' }">
            <UserRound class="icon dropdown-item-icon" aria-hidden="true" />
            {{ t("vue.account.title") }}
          </BDropdownItem>
          <BDropdownItem :to="{ name: 'about' }">
            <Info class="icon dropdown-item-icon" aria-hidden="true" />
            {{ t("vue.about.title") }}
          </BDropdownItem>
          <li>
            <form method="post" :action="logout" @submit="signOut">
              <input type="hidden" name="csrfmiddlewaretoken">
              <button type="submit" class="dropdown-item">
                <LogOut class="icon dropdown-item-icon" aria-hidden="true" />
                {{ t("web.logout") }}
              </button>
            </form>
          </li>
        </BNavItemDropdown>
      </ul>
    </div>
  </header>
</template>
