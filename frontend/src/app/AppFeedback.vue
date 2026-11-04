<script setup lang="ts">
// The toasts of notify() and the dialog of confirm() (UI-07). A toast that reports success goes by itself and is
// read out politely (`role="status"`); an error stays until closed and is read out at once (`role="alert"`). A toast
// with an undo offers "Undo" and stays longer; taking it back closes the toast and says how that went.
import { BButton, BToast } from "bootstrap-vue-next";
import ConfirmDialog from "./ConfirmDialog.vue";
import { type Note, problem, useFeedback } from "./feedback";
import { useTexts } from "./session";

// Milliseconds a toast that is no error stays, and one that offers to undo.
const SHOWN = 6_000;
const UNDO_SHOWN = 10_000;

const feedback = useFeedback();
const { t } = useTexts();

function shown(note: Note): true | number {
  if (note.kind === "danger") {
    return true;
  }
  return note.undo === undefined ? SHOWN : UNDO_SHOWN;
}

async function takeBack(note: Note): Promise<void> {
  if (note.undo === undefined) {
    return;
  }
  feedback.dismiss(note.id);
  try {
    feedback.notify(await note.undo());
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  }
}
</script>

<template>
  <div class="toast-container feedback-toasts p-3">
    <BToast
      v-for="note in feedback.notes"
      :key="note.id"
      :model-value="shown(note)"
      :variant="note.kind"
      :is-status="note.kind !== 'danger'"
      :close-label="t('vue.feedback.close')"
      no-progress
      @hidden="feedback.dismiss(note.id)"
    >
      <div class="d-flex flex-wrap align-items-center gap-2">
        <span class="flex-grow-1">{{ note.text }}</span>
        <BButton
          v-if="note.undo !== undefined"
          size="sm"
          variant="secondary"
          @click="takeBack(note)"
        >
          {{ t("vue.feedback.undo") }}
        </BButton>
      </div>
    </BToast>
  </div>
  <ConfirmDialog />
</template>
