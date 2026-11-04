<script setup lang="ts">
// The page after the session ended (UI-03): it says why, from a fixed list (signed out, the session expired, the
// password changed elsewhere, the account was removed), and opens the sign-in after a few seconds it counts down
// visibly. Any key, click or focus stops the countdown (WCAG 2.2.1); "Sign in now" opens it at once. Screen readers
// hear the reason and the wait once, not every second. Only the figure changes, nothing moves.
import { LogIn } from "@lucide/vue";
import { onMounted, onScopeDispose, ref } from "vue";
import { useTexts } from "../texts";
import { browser } from "./browser";
import type { SignedOutStart } from "./start";

const props = defineProps<{ start: SignedOutStart }>();

const { t } = useTexts();
const left = ref(props.start.seconds);
const counting = ref(true);
const reason = `web.signed_out.reason_${props.start.reason.replace("-", "_")}`;

let timer: ReturnType<typeof setInterval> | undefined;
const STOPPED_BY = ["keydown", "pointerdown", "focusin"] as const;

function stop(): void {
  clearInterval(timer);
  counting.value = false;
  for (const kind of STOPPED_BY) {
    document.removeEventListener(kind, stop, true);
  }
}

onMounted(() => {
  timer = setInterval(() => {
    left.value -= 1;
    if (left.value <= 0) {
      stop();
      browser.open(props.start.login);
    }
  }, 1000);
  for (const kind of STOPPED_BY) {
    document.addEventListener(kind, stop, true);
  }
});
onScopeDispose(stop);
</script>

<template>
  <div class="card card-md">
    <div class="card-body">
      <h1 class="h3 text-center mb-4">
        {{ t("web.signed_out.title") }}
      </h1>
      <div role="status">
        <p>{{ t(reason) }}</p>
        <p v-if="counting">
          <span aria-hidden="true">{{ t("web.signed_out.countdown", { seconds: left }) }}</span>
          <span class="visually-hidden">{{ t("web.signed_out.countdown", { seconds: start.seconds }) }}</span>
        </p>
      </div>
      <p v-if="!counting">
        {{ t("web.signed_out.stopped") }}
      </p>
      <a class="btn btn-primary" :href="start.login">
        <LogIn class="icon" aria-hidden="true" /> {{ t("web.signed_out.now") }}
      </a>
    </div>
  </div>
</template>
