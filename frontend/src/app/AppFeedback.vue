<script setup lang="ts">
// The toasts of notify() and the dialog of confirm() (UI-07). A toast that reports success goes by itself and is
// read out politely (`role="status"`); an error stays until closed and is read out at once (`role="alert"`).
import { BToast } from "bootstrap-vue-next";
import ConfirmDialog from "./ConfirmDialog.vue";
import { useFeedback } from "./feedback";
import { useTexts } from "./session";

// Milliseconds a toast that is no error stays.
const SHOWN = 6_000;

const feedback = useFeedback();
const { t } = useTexts();
</script>

<template>
  <div class="toast-container feedback-toasts p-3">
    <BToast
      v-for="note in feedback.notes"
      :key="note.id"
      :model-value="note.kind === 'danger' ? true : SHOWN"
      :variant="note.kind"
      :body="note.text"
      :is-status="note.kind !== 'danger'"
      :close-label="t('vue.feedback.close')"
      no-progress
      @hidden="feedback.dismiss(note.id)"
    />
  </div>
  <ConfirmDialog />
</template>
