<script setup lang="ts">
// The frame of the app in small (UI-05, UI-11): the sidebar with the view shown and another one, the bar above a
// view with its heading and text. Each part takes its own tokens, `color-sidebar-*`, `color-header-background` and
// `color-heading`, with the classes of the real frame; here it stands in the flow of the page instead of at its edge.
import { Activity, ListChecks, Search } from "@lucide/vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();
</script>

<template>
  <div class="workbench-frame">
    <div class="navbar navbar-vertical navbar-expand">
      <span class="navbar-brand">{{ t("vue.workbench.sample.program") }}</span>
      <ul class="navbar-nav">
        <li class="nav-item">
          <a class="nav-link active" href="#frame">
            <span class="nav-link-icon"><Activity class="icon" aria-hidden="true" /></span>
            <span class="nav-link-title">{{ t("vue.status.title") }}</span>
          </a>
        </li>
        <li class="nav-item">
          <a class="nav-link" href="#frame">
            <span class="nav-link-icon"><ListChecks class="icon" aria-hidden="true" /></span>
            <span class="nav-link-title">{{ t("vue.jobs.title") }}</span>
          </a>
        </li>
      </ul>
    </div>
    <div class="workbench-frame-view">
      <div class="workbench-frame-bar">
        <Search class="icon" aria-hidden="true" />
        <span class="text-secondary">{{ t("vue.palette.open") }}</span>
      </div>
      <div class="workbench-frame-body">
        <p class="h3">
          {{ t("vue.workbench.sample.heading") }}
        </p>
        <p class="mb-0">
          {{ t("vue.workbench.sample.text") }}
          <span class="text-secondary">{{ t("vue.workbench.sample.hint") }}</span> <a href="#frame">{{ t("vue.workbench.sample.link") }}</a>
        </p>
      </div>
    </div>
  </div>
</template>
