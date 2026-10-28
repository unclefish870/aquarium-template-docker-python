<script setup lang="ts">
// The frame of the app: its own navigation between the views, the views below it.
import { onMounted, provide } from "vue";
import { type Texts, text } from "../texts";
import { DEVELOPMENT, TEXTS } from "./context";
import { useEventsStore } from "./store";

const props = defineProps<{
  base: string;
  source: string;
  texts: Texts;
  admin: boolean;
  development: boolean;
}>();

provide(TEXTS, props.texts);
provide(DEVELOPMENT, props.development);
const store = useEventsStore();
onMounted(() => store.load(props.source));
</script>

<template>
  <nav class="actions" :aria-label="text(texts, 'vue.app.nav')">
    <RouterLink :to="{ name: 'overview' }">
      {{ text(texts, "vue.app.overview") }}
    </RouterLink>
    <RouterLink :to="{ name: 'events' }">
      {{ text(texts, "vue.app.events") }}
    </RouterLink>
    <!-- aquarium:begin block api-docs -->
    <RouterLink v-if="admin" :to="{ name: 'api' }">
      {{ text(texts, "vue.api.nav") }}
    </RouterLink>
    <!-- aquarium:end block api-docs -->
  </nav>
  <p v-if="store.state === 'failed'" class="message error" role="alert">
    {{ text(texts, "vue.events.failed") }}
    <button type="button" @click="store.load()">
      {{ text(texts, "vue.app.reload") }}
    </button>
  </p>
  <p v-if="!store.loaded && store.state === 'loading'">
    {{ text(texts, "vue.events.loading") }}
  </p>
  <div v-if="store.loaded" :aria-busy="store.state === 'loading'">
    <RouterView />
  </div>
</template>
