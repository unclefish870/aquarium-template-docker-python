<script setup lang="ts">
// The frame of the app (UI-05): it reads the session and the texts first and shows placeholders until both are
// there, then the navigation, the view of the address, and the feedback of notify() and confirm(). The session is
// polled, so that a changed role, theme or program version shows without a reload. Sign-out is a form to Django's
// POST /logout. The frame also holds what every view shares (STK-02): the account's theme on <html>, the keyboard
// shortcuts with the command palette and their help, the notices for a lost connection and a new version.
import { useQuery } from "@pinia/colada";
import { useTitle } from "@vueuse/core";
import {
  BButton,
  BCollapse,
  BNavbar,
  BNavbarBrand,
  BNavbarNav,
  BNavbarToggle,
  BNavItem,
  BNavText,
  BPlaceholder,
} from "bootstrap-vue-next";
import { computed, provide, ref, watch, watchEffect } from "vue";
import { RouterView, useRoute, useRouter } from "vue-router";
import { CSRF_COOKIE } from "../api/generated";
import { csrfToken } from "../api/http";
import InitialsAvatar from "../components/InitialsAvatar.vue";
import { type Params, translate } from "../texts";
import AppFeedback from "./AppFeedback.vue";
import AppNotices from "./AppNotices.vue";
import CommandPalette from "./CommandPalette.vue";
import { useConnectionWatch, useLastLanguage } from "./connection";
import { routeEntries, themeEntries } from "./palette";
import { usePolling } from "./polling";
import { sessionQuery, TEXTS, textsQuery } from "./session";
import ShortcutHelp from "./ShortcutHelp.vue";
import { useShortcuts } from "./shortcuts";
import { applyTheme, useLastTheme, useThemeChoice } from "./theme";
import ThemeSwitch from "./ThemeSwitch.vue";
import { useUpdates } from "./updates";

// Milliseconds before texts that could not be loaded are asked for again; without them nothing can be said.
const RETRY = 5_000;

const session = useQuery(sessionQuery);
const loaded = useQuery(textsQuery);
usePolling(session);
useConnectionWatch();
watch(loaded.error, (error) => {
  if (error !== null) {
    setTimeout(() => void loaded.refetch(), RETRY);
  }
});

const texts = computed(() => loaded.data.value ?? { language: "en", texts: {} });
provide(TEXTS, texts);
const ready = computed(() => session.data.value !== undefined && loaded.data.value !== undefined);
const t = (key: string, params?: Params) => translate(texts.value, key, params);

const route = useRoute();
const program = computed(() => session.data.value?.program.name ?? "");
useTitle(computed(() => (ready.value ? `${t(route.meta.title ?? "vue.app.title")} · ${program.value}` : null)));
const lastLanguage = useLastLanguage();
watchEffect(() => {
  document.documentElement.lang = texts.value.language;
  if (loaded.data.value !== undefined) {
    lastLanguage.value = loaded.data.value.language;
  }
});

const lastTheme = useLastTheme();
const theme = computed(() => session.data.value?.account.theme ?? lastTheme.get());
watchEffect(() => {
  applyTheme(theme.value);
  if (session.data.value !== undefined) {
    lastTheme.set(theme.value);
  }
});

// The version the page was loaded with; another one in the polled session is a new version of the program.
const updates = useUpdates();
watch(
  () => session.data.value?.program.version,
  (now, before) => {
    if (before !== undefined && now !== undefined && now !== before) {
      updates.offer();
    }
  },
);

const admin = computed(() => session.data.value?.account.admin === true);
// The token when the form leaves, not when the page loaded: signing in again in another tab gives a new one.
function signOut(event: Event): void {
  const form = event.target as HTMLFormElement;
  (form.elements.namedItem("csrfmiddlewaretoken") as HTMLInputElement).value = csrfToken(CSRF_COOKIE);
}

const router = useRouter();
const choice = useThemeChoice(t);
const palette = ref(false);
const help = ref(false);
const entries = computed(() => [
  ...routeEntries(router, admin.value, t),
  ...themeEntries(t, (chosen) => void choice.choose(chosen)),
]);
useShortcuts({
  palette: () => {
    help.value = false;
    palette.value = ready.value && !palette.value;
  },
  help: () => {
    palette.value = false;
    help.value = ready.value;
  },
});
</script>

<template>
  <div v-if="!ready" class="container py-4">
    <AppNotices />
    <div class="placeholder-glow" aria-busy="true">
      <BPlaceholder cols="3" size="lg" class="mb-4" />
      <BPlaceholder cols="7" />
      <BPlaceholder cols="5" />
    </div>
  </div>
  <template v-else-if="session.data.value !== undefined">
    <a class="skip" href="#main">{{ t("web.skip") }}</a>
    <BNavbar toggleable="md" container="lg" class="app-bar">
      <BNavbarBrand :to="{ name: 'overview' }">
        {{ program }}
      </BNavbarBrand>
      <BNavbarToggle target="app-nav" :label="t('vue.app.menu')" />
      <BCollapse id="app-nav" is-nav>
        <BNavbarNav :aria-label="t('vue.app.nav')">
          <BNavItem :to="{ name: 'overview' }">
            {{ t("vue.app.overview") }}
          </BNavItem>
          <BNavItem v-if="admin" :to="{ name: 'events' }">
            {{ t("vue.app.events") }}
          </BNavItem>
          <!-- aquarium:begin block api-docs -->
          <BNavItem v-if="admin" :to="{ name: 'api' }">
            {{ t("vue.api.nav") }}
          </BNavItem>
          <!-- aquarium:end block api-docs -->
          <!-- The pages from before the app had its own; they go once the app shows the same (UI-05). -->
          <li class="nav-item">
            <a class="nav-link" href="/status">{{ t("web.nav.status") }}</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="/settings">{{ t("web.nav.settings") }}</a>
          </li>
          <li v-if="admin" class="nav-item">
            <a class="nav-link" href="/backup">{{ t("web.nav.backup") }}</a>
          </li>
        </BNavbarNav>
        <BNavbarNav class="ms-md-auto align-items-md-center">
          <li class="nav-item">
            <BButton
              variant="link"
              class="nav-link"
              :aria-keyshortcuts="'Control+K Meta+K'"
              @click="palette = true"
            >
              {{ t("vue.palette.open") }}
            </BButton>
          </li>
          <ThemeSwitch :current="theme" :busy="choice.busy.value" @choose="choice.choose" />
          <BNavText class="d-flex align-items-center gap-2">
            <InitialsAvatar :name="session.data.value.account.name" />
            {{ t("vue.app.account", { name: session.data.value.account.name }) }}
          </BNavText>
          <li class="nav-item">
            <form method="post" action="/logout" @submit="signOut">
              <input type="hidden" name="csrfmiddlewaretoken">
              <BButton type="submit" variant="link" class="nav-link">
                {{ t("web.logout") }}
              </BButton>
            </form>
          </li>
        </BNavbarNav>
      </BCollapse>
    </BNavbar>
    <main id="main" class="container-lg py-4">
      <AppNotices />
      <RouterView />
    </main>
    <AppFeedback />
    <CommandPalette v-model="palette" :entries="entries" />
    <ShortcutHelp v-model="help" />
  </template>
</template>
