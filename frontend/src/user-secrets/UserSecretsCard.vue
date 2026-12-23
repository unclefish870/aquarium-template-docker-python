<script setup lang="ts">
// The way from the profile to what the signed-in user stored to sign in elsewhere (SEC-05, block `user-secrets`);
// without a need of the program there is nothing to store and no card.
import { KeyRound } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { useTexts } from "../texts";
import { userSecretsQuery } from "./user-secrets";

const { t } = useTexts();
const list = useQuery(userSecretsQuery);
const any = computed(() => (list.data.value?.secrets.length ?? 0) > 0);
</script>

<template>
  <section v-if="any" class="card">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.user_secrets.title") }}
      </h2>
    </div>
    <div class="card-body vstack gap-3">
      <p class="mb-0">
        {{ t("vue.user_secrets.card") }}
      </p>
      <div>
        <RouterLink :to="{ name: 'userSecrets' }" class="btn btn-outline-primary">
          <KeyRound class="icon" aria-hidden="true" />
          {{ t("vue.user_secrets.manage") }}
        </RouterLink>
      </div>
    </div>
  </section>
</template>
