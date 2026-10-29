<script setup lang="ts">
// The first view: who is signed in, the program's version, and for administrators the polled events by level and
// the newest one. The status page replaces it (UI-13).
import { useQuery } from "@pinia/colada";
import { computed } from "vue";
import EventSummary from "../../components/EventSummary.vue";
import { sessionQuery, useTexts } from "../session";

const { t } = useTexts();
const session = useQuery(sessionQuery);
const admin = computed(() => session.data.value?.account.admin === true);
</script>

<template>
  <h1 class="h3">
    {{ t("vue.app.overview") }}
  </h1>
  <p v-if="session.data.value">
    {{ t("web.status.version", { version: session.data.value.program.version }) }}
  </p>
  <EventSummary v-if="admin" />
</template>
