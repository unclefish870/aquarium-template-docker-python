<script setup lang="ts">
// The head of a view (UI-05): an optional line above the title, the title as the page's one <h1>, and the view's
// actions on the right, grouped as Tabler's button list. Every view starts with it. A view of the administration
// (`meta.area` of its route) gets a button back to the administration's tiles above the title.
import { ArrowLeft } from "@lucide/vue";
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";
import { useTexts } from "../session";

defineProps<{ title: string; pretitle?: string }>();

const { t } = useTexts();
const route = useRoute();
const back = computed(() => route.meta.area === "admin");
</script>

<template>
  <div class="page-header d-print-none">
    <div v-if="back" class="mb-3">
      <RouterLink :to="{ name: 'admin' }" class="btn btn-sm btn-outline-secondary">
        <ArrowLeft class="icon" aria-hidden="true" />
        {{ t("vue.admin.back") }}
      </RouterLink>
    </div>
    <div class="row g-2 align-items-center">
      <div class="col">
        <div v-if="pretitle" class="page-pretitle">
          {{ pretitle }}
        </div>
        <h1 class="page-title">
          {{ title }}
        </h1>
      </div>
      <div v-if="$slots.actions" class="col-auto ms-auto">
        <div class="btn-list">
          <slot name="actions" />
        </div>
      </div>
    </div>
  </div>
</template>
