<script setup lang="ts">
// The workbench's section (UI-12). The API reference (block external-access): Swagger UI inside one wrapper on the
// administration page "API", for administrators only; "Try it out" in development mode. It is the only place Swagger UI
// appears, so the workbench links to it instead of drawing it twice.
import { BookOpen } from "@lucide/vue";
import { RouterLink } from "vue-router";
import { useTexts } from "../app/session";

const { t } = useTexts();
</script>

<template>
  <RouterLink :to="{ name: 'api' }" class="btn btn-outline-secondary">
    <BookOpen class="icon" aria-hidden="true" />
    {{ t("vue.api.title") }}
  </RouterLink>
</template>
