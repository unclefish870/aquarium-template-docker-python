<script setup lang="ts">
// The views of the app as the sidebar's list (UI-05), the same on a wide screen and in the side panel of a narrow
// one. Each entry has its Lucide icon beside the name. The program's own views (project/routes.ts) come first; the
// views of the frame (status, jobs, schedules, backups, the settings, the administration) fold into one entry
// "System" below them, which unfolds by itself while one of its views is shown. Only the views the account's role opens (rights.ts, UI-04): the
// backups with `dir backup`, the settings for administrators, the administration once one of its tiles opens; its
// entry stays marked on each of its views. A build of the dev container adds the workbench (UI-12).
import {
  Activity,
  Archive,
  CalendarClock,
  ChevronDown,
  ListChecks,
  Palette,
  Server,
  Settings,
  ShieldCheck,
} from "@lucide/vue";
import { BCollapse, BNavItem } from "bootstrap-vue-next";
import { computed, ref, useId, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { PROJECT_NAV } from "../../project/routes";
import { type Grants, may, opens } from "../rights";
import { useTexts } from "../session";

const props = defineProps<{ grants: Grants }>();

// The views of the frame outside the administration, the details of a job with its list.
const SYSTEM_VIEWS: ReadonlySet<unknown> = new Set(["status", "jobs", "job", "schedules", "backups", "settings"]);

const { t } = useTexts();
const route = useRoute();
const router = useRouter();
const administering = computed(() => route.name === "admin" || route.meta.area === "admin");
const backups = computed(() => may(props.grants, "dirBackup"));
const settings = computed(() => opens(router.resolve({ name: "settings" }).meta, props.grants));
// The program's own views (project/routes.ts) that the account's role opens.
const own = computed(() =>
  PROJECT_NAV.filter((entry) => {
    const view = router.getRoutes().find((route) => route.name === entry.name);
    return view !== undefined && opens(view.meta, props.grants);
  }),
);
const administration = computed(() =>
  router.getRoutes().some((view) => view.meta.area === "admin" && opens(view.meta, props.grants)),
);
const inSystem = computed(() => administering.value || SYSTEM_VIEWS.has(route.name));
const unfolded = ref(inSystem.value);
watch(inSystem, (shown) => {
  if (shown) {
    unfolded.value = true;
  }
});
const system = useId();
const workbench = __WORKBENCH__;
</script>

<template>
  <ul class="navbar-nav" :aria-label="t('vue.app.nav')">
    <!-- The program's own views stand here, above "System" (project/routes.ts). -->
    <BNavItem v-for="entry in own" :key="entry.name" :to="{ name: entry.name }">
      <span class="nav-link-icon"><component :is="entry.icon" class="icon" aria-hidden="true" /></span>
      <span class="nav-link-title">{{ t(entry.title) }}</span>
    </BNavItem>
    <li class="nav-item">
      <button
        type="button"
        class="nav-link app-nav-group"
        :aria-expanded="unfolded"
        :aria-controls="system"
        @click="unfolded = !unfolded"
      >
        <span class="nav-link-icon"><Server class="icon" aria-hidden="true" /></span>
        <span class="nav-link-title">{{ t("vue.app.system") }}</span>
        <ChevronDown class="icon app-nav-chevron" aria-hidden="true" />
      </button>
      <BCollapse
        :id="system"
        v-model="unfolded"
        tag="ul"
        class="navbar-nav app-nav-views"
      >
        <BNavItem :to="{ name: 'status' }">
          <span class="nav-link-icon"><Activity class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.status.title") }}</span>
        </BNavItem>
        <BNavItem :to="{ name: 'jobs' }">
          <span class="nav-link-icon"><ListChecks class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.jobs.title") }}</span>
        </BNavItem>
        <BNavItem :to="{ name: 'schedules' }">
          <span class="nav-link-icon"><CalendarClock class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.schedules.title") }}</span>
        </BNavItem>
        <BNavItem v-if="backups" :to="{ name: 'backups' }">
          <span class="nav-link-icon"><Archive class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.backups.title") }}</span>
        </BNavItem>
        <BNavItem v-if="settings" :to="{ name: 'settings' }">
          <span class="nav-link-icon"><Settings class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.settings.title") }}</span>
        </BNavItem>
        <BNavItem v-if="administration" :to="{ name: 'admin' }" :active="administering">
          <span class="nav-link-icon"><ShieldCheck class="icon" aria-hidden="true" /></span>
          <span class="nav-link-title">{{ t("vue.admin.title") }}</span>
        </BNavItem>
      </BCollapse>
    </li>
    <BNavItem v-if="workbench" :to="{ name: 'styleguide' }">
      <span class="nav-link-icon"><Palette class="icon" aria-hidden="true" /></span>
      <span class="nav-link-title">{{ t("vue.workbench.title") }}</span>
    </BNavItem>
  </ul>
</template>
