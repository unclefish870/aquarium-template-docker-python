<script setup lang="ts">
// The way from the profile to the signed-in user's accesses from outside (UI-18, block `external-access`): what they
// are for, and the page where they are made and revoked.
import { Plug } from "@lucide/vue";
import { RouterLink } from "vue-router";
import { useTexts } from "../texts";

const { t } = useTexts();
</script>

<template>
  <section class="card">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.accesses.title") }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <p class="mb-0">
        {{ t("vue.accesses.card") }}
      </p>
      <div>
        <RouterLink :to="{ name: 'accesses' }" class="btn btn-outline-primary">
          <Plug class="icon" aria-hidden="true" />
          {{ t("vue.accesses.manage") }}
        </RouterLink>
      </div>
    </div>
  </section>
</template>
