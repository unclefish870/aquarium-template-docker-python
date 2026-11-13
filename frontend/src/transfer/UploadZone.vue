<script setup lang="ts">
// Upload of one file (module `transfer`, STK-02): drop it on the zone or choose it with the button. It goes in pieces,
// with progress, pause, continue and cancel; after a broken line or a reload the same file continues where it
// stopped. Once the server's purpose took the file, `done` gives its answer, such as the name of a backup, with the
// upload's ID. Every
// upload of a program goes through this component (or `useUpload` behind it), in the app and on the setup page.
import { FileUp, Pause, Play, X } from "@lucide/vue";
import { BButton, BProgress } from "bootstrap-vue-next";
import { computed, ref, useTemplateRef } from "vue";
import { useTexts } from "../texts";
import { useUpload } from "./upload";

const props = defineProps<{
  /** The purpose on the server, such as `backup`. */
  purpose: string;
  /** The name of the CSRF cookie. */
  csrfCookie: string;
  /** What to drop or choose, in a few words. */
  label: string;
  /** A line below, such as the endings and the largest size. */
  hint?: string;
  /** The file endings the chooser offers, such as `.tar.gz,.enc`. */
  accept?: string;
  /** Where uploads are announced; the setup page has its own address. */
  endpoint?: string;
  /** Headers each request adds, such as the one-time code of the setup. */
  headers?: () => Record<string, string>;
  disabled?: boolean;
}>();
const emit = defineEmits<{ done: [result: Record<string, string>, id: string, file: File] }>();

const { t, format } = useTexts();
const upload = useUpload({
  purpose: props.purpose,
  csrfCookie: props.csrfCookie,
  endpoint: props.endpoint,
  headers: props.headers,
});
const { phase, sent, total, error } = upload;
const chooser = useTemplateRef<HTMLInputElement>("chooser");
const dragging = ref(false);
const busy = computed(() => phase.value === "running" || phase.value === "paused");
const megabytes = (bytes: number) => format(Math.round(bytes / 100_000) / 10);
// What a screen reader hears: the progress in tenths of the file, not each piece of it (UI-14).
const told = computed(() =>
  total.value > 0 ? (Math.floor((sent.value / total.value) * 10) / 10) * total.value : 0,
);
const progress = (bytes: number) =>
  t(phase.value === "paused" ? "vue.transfer.paused" : "vue.transfer.sending", {
    sent: megabytes(bytes),
    total: megabytes(total.value),
  });

async function take(file: File | undefined): Promise<void> {
  if (file === undefined || busy.value || props.disabled) {
    return;
  }
  const result = await upload.start(file);
  if (result !== null) {
    emit("done", result, upload.id.value ?? "", file);
  }
}

function dropped(event: DragEvent): void {
  dragging.value = false;
  void take(event.dataTransfer?.files[0]);
}

function chosen(event: Event): void {
  const field = event.target as HTMLInputElement;
  void take(field.files?.[0]);
  field.value = ""; // the same file again starts a new upload
}
</script>

<template>
  <section
    class="upload-zone card"
    :class="{ 'border-primary': dragging }"
    :aria-label="label"
    @dragover.prevent="dragging = !disabled"
    @dragleave="dragging = false"
    @drop.prevent="dropped"
  >
    <div class="card-body text-center">
      <template v-if="!busy">
        <FileUp class="icon mb-2 text-secondary" aria-hidden="true" />
        <p class="mb-1">
          {{ label }}
        </p>
        <p v-if="hint" class="text-secondary mb-3">
          {{ hint }}
        </p>
        <input
          ref="chooser"
          type="file"
          class="d-none"
          :aria-label="label"
          :accept="accept"
          :disabled="disabled"
          @change="chosen"
        >
        <BButton variant="outline-primary" :disabled="disabled" @click="chooser?.click()">
          {{ t("vue.transfer.choose") }}
        </BButton>
      </template>
      <template v-else>
        <p class="mb-2">
          {{ progress(sent) }}
        </p>
        <p class="visually-hidden" role="status">
          {{ progress(told) }}
        </p>
        <BProgress
          :value="sent"
          :max="Math.max(total, 1)"
          class="progress-sm mb-3"
          :aria-label="t('vue.transfer.progress')"
        />
        <div class="btn-list justify-content-center">
          <BButton
            v-if="phase === 'running'"
            size="sm"
            variant="outline-secondary"
            @click="upload.pause()"
          >
            <Pause class="icon" aria-hidden="true" /> {{ t("vue.transfer.pause") }}
          </BButton>
          <BButton
            v-else
            size="sm"
            variant="outline-primary"
            @click="upload.resume()"
          >
            <Play class="icon" aria-hidden="true" /> {{ t("vue.transfer.resume") }}
          </BButton>
          <BButton size="sm" variant="outline-danger" @click="upload.cancel()">
            <X class="icon" aria-hidden="true" /> {{ t("vue.transfer.cancel") }}
          </BButton>
        </div>
      </template>
      <p v-if="phase === 'failed'" class="text-danger mt-3 mb-0" role="alert">
        {{ t("vue.transfer.failed") }} {{ error }}
      </p>
    </div>
  </section>
</template>
