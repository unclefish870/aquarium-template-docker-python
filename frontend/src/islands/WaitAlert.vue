<script setup lang="ts">
// The wait of the sign-in throttle (SEC-09): the seconds count down, then it says one can try again. Screen readers
// hear the wait once and its end, not every second; the form keeps its button locked meanwhile.
import { onScopeDispose, ref } from "vue";
import { useTexts } from "../texts";

const props = defineProps<{ seconds: number }>();
const emit = defineEmits<{ over: [] }>();

const { t } = useTexts();
const left = ref(props.seconds);
const timer = setInterval(() => {
  left.value -= 1;
  if (left.value <= 0) {
    clearInterval(timer);
    emit("over");
  }
}, 1000);
onScopeDispose(() => clearInterval(timer));
</script>

<template>
  <div v-if="left > 0" class="alert alert-warning mb-0" role="alert">
    <span aria-hidden="true">{{ t("web.login.wait", { seconds: left }) }}</span>
    <span class="visually-hidden">{{ t("web.login.wait", { seconds }) }}</span>
  </div>
  <div v-else class="alert alert-info mb-0" role="status">
    {{ t("web.login.ready") }}
  </div>
</template>
