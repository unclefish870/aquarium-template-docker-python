<script setup lang="ts">
// The frame of the app (UI-05): it reads the session and the texts first and shows placeholders until both are
// there, then Tabler's layout: the views in a sidebar (on a narrow screen in a side panel), the bar with the command
// palette, the theme and the account above the view of the address, the program's version below it, and the feedback
// of notify() and confirm(). The session is polled, so that a changed role, theme or program version shows without a
// reload. The frame also holds what every view shares (STK-02): the account's theme on <html>, the keyboard shortcuts
// with the command palette and their help, the notices for a lost connection and a new version, the error ID of an
// error no view caught, the step with the other tabs (tabs.ts), and motion-v following the device's reduced motion
// (components/motion.ts), and the signals of the account's jobs outside the page (signals.ts), with the block feedback
// also its tones, speech and notifications (feedback/cues.ts).
import { useQuery } from "@pinia/colada";
import { useTitle } from "@vueuse/core";
import { BOffcanvas, BPlaceholder } from "bootstrap-vue-next";
import { MotionConfig } from "motion-v";
import { computed, provide, ref, watch, watchEffect } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";
import { useCues } from "../feedback/cues"; // aquarium:block feedback
import { type Params, translate } from "../texts";
import AppFeedback from "./AppFeedback.vue";
import AppNotices from "./AppNotices.vue";
import CommandPalette from "./CommandPalette.vue";
import { useConnectionWatch, useLastLanguage } from "./connection";
import { lastErrorId } from "./errors";
import { useFeedback } from "./feedback";
import AppFooter from "./frame/AppFooter.vue";
import AppHeader from "./frame/AppHeader.vue";
import AppNav from "./frame/AppNav.vue";
import { routeEntries, themeEntries } from "./palette";
import { grantsOf } from "./rights";
import { usePolling } from "./polling";
import { sessionQuery, TEXTS, textsQuery } from "./session";
import ShortcutHelp from "./ShortcutHelp.vue";
import { useShortcuts } from "./shortcuts";
import { useSignals } from "./signals";
import { useTabs } from "./tabs";
import { applyTheme, useLastTheme, useThemeChoice } from "./theme";
import { useUpdates } from "./updates";

// Milliseconds before texts that could not be loaded are asked for again; without them nothing can be said.
const RETRY = 5_000;

const session = useQuery(sessionQuery);
const loaded = useQuery(textsQuery);
usePolling(session);
useConnectionWatch();
useTabs();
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
useSignals();
useCues(t, () => texts.value.language); // aquarium:block feedback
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

// An error no view caught, with the ID under which the log has it (errors.ts, LOG-05).
const feedback = useFeedback();
watch(lastErrorId, (errorId) => {
  if (errorId !== null) {
    feedback.notify(t("vue.error.interface", { error_id: errorId }), "danger");
  }
});

const grants = computed(() => grantsOf(session.data.value?.account));
// The side panel with the views on a narrow screen; it closes once a view is chosen.
const menu = ref(false);
watch(
  () => route.fullPath,
  () => {
    menu.value = false;
  },
);

const router = useRouter();
const choice = useThemeChoice(t);
const palette = ref(false);
const help = ref(false);
const entries = computed(() => [
  ...routeEntries(router, grants.value, t),
  ...themeEntries(t, session.data.value?.account.name ?? "", (chosen) => void choice.choose(chosen)),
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
  <MotionConfig reduced-motion="user">
    <div v-if="!ready" class="container py-4">
      <AppNotices />
      <div class="placeholder-glow" aria-busy="true">
        <BPlaceholder cols="3" size="lg" class="mb-4" />
        <BPlaceholder cols="7" />
        <BPlaceholder cols="5" />
      </div>
    </div>
    <div v-else-if="session.data.value !== undefined" class="page">
      <a class="skip-link visually-hidden-focusable" href="#main">{{ t("web.skip") }}</a>
      <aside class="navbar navbar-vertical navbar-expand-lg d-none d-lg-flex" data-bs-theme="dark">
        <div class="container-fluid">
          <RouterLink :to="{ name: 'status' }" class="navbar-brand">
            {{ program }}
          </RouterLink>
          <nav class="navbar-collapse">
            <AppNav :grants="grants" />
          </nav>
        </div>
      </aside>
      <BOffcanvas
        v-model="menu"
        :title="program"
        lazy
        class="app-menu"
      >
        <nav class="navbar">
          <AppNav :grants="grants" />
        </nav>
      </BOffcanvas>
      <div class="page-wrapper">
        <AppHeader
          :program="program"
          :account="session.data.value.account.name"
          :theme="theme"
          :busy="choice.busy.value"
          @menu="menu = true"
          @palette="palette = true"
          @choose="choice.choose"
        />
        <main id="main" class="page-body">
          <div class="container-xl">
            <AppNotices />
            <RouterView />
          </div>
        </main>
        <AppFooter :program="program" :version="session.data.value.program.version" />
      </div>
      <AppFeedback />
      <CommandPalette v-model="palette" :entries="entries" />
      <ShortcutHelp v-model="help" />
    </div>
  </MotionConfig>
</template>
