<script setup lang="ts">
// The views of the app as the sidebar's list (UI-05), the same on a wide screen and in the side panel of a narrow
// one. Each entry has its Lucide icon beside the name. Only the views the account's role opens (rights.ts, UI-04):
// the backups with `dir backup`, the administration once one of its tiles opens; its entry stays marked on each of
// its views. A build of the dev container adds the workbench (UI-12).
import { Activity, Archive, CalendarClock, ListChecks, Palette, ShieldCheck } from "@lucide/vue";
import { BNavItem } from "bootstrap-vue-next";
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { type Grants, may, opens } from "../rights";
import { useTexts } from "../session";

const props = defineProps<{ grants: Grants }>();

const { t } = useTexts();
const route = useRoute();
const router = useRouter();
const administering = computed(() => route.name === "admin" || route.meta.area === "admin");
const backups = computed(() => may(props.grants, "dirBackup"));
const administration = computed(() =>
  router.getRoutes().some((view) => view.meta.area === "admin" && opens(view.meta, props.grants)),
);
const workbench = __WORKBENCH__;
</script>

<template>
  <ul class="navbar-nav" :aria-label="t('vue.app.nav')">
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
    <BNavItem v-if="administration" :to="{ name: 'admin' }" :active="administering">
      <span class="nav-link-icon"><ShieldCheck class="icon" aria-hidden="true" /></span>
      <span class="nav-link-title">{{ t("vue.admin.title") }}</span>
    </BNavItem>
    <BNavItem v-if="workbench" :to="{ name: 'styleguide' }">
      <span class="nav-link-icon"><Palette class="icon" aria-hidden="true" /></span>
      <span class="nav-link-title">{{ t("vue.workbench.title") }}</span>
    </BNavItem>
  </ul>
</template>
