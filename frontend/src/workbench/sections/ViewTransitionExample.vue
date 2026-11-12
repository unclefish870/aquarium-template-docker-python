<script setup lang="ts">
// The change of page (View Transitions API, app/transitions.ts): the same cross-fade as between two views of the app,
// here between two cards. With reduced motion, or in a browser without the API, the card changes at once.
import { BButton } from "bootstrap-vue-next";
import { ref } from "vue";
import { useTexts } from "../../app/session";
import { canTransition, transition } from "../../app/transitions";

const { t } = useTexts();
const second = ref(false);
const fades = canTransition();

const swap = () => transition(() => void (second.value = !second.value));
</script>

<template>
  <div class="vstack gap-3">
    <div class="card">
      <div class="card-body">
        {{ second ? t("vue.workbench.sample.view_second") : t("vue.workbench.sample.view_first") }}
      </div>
    </div>
    <div class="d-flex flex-wrap align-items-center gap-2">
      <BButton variant="outline-secondary" @click="swap">
        {{ t("vue.workbench.sample.view_swap") }}
      </BButton>
      <span class="text-secondary">
        {{ fades ? t("vue.workbench.sample.view_fades") : t("vue.workbench.sample.view_at_once") }}
      </span>
    </div>
  </div>
</template>
