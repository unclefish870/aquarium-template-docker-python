<script setup lang="ts">
// Feedback and confirmation (UI-07): notify() for news that passes, with "undo" where a change can be taken back,
// errors stay until closed; confirm() asks before a change, with the dry run's lines word by word.
import { BButton } from "bootstrap-vue-next";
import { useFeedback } from "../../app/feedback";
import { useTexts } from "../../app/session";

const { t } = useTexts();
const feedback = useFeedback();

function saved(): void {
  feedback.notify(t("vue.workbench.sample.saved"), "success", async () => t("vue.workbench.sample.undone"));
}

function failed(): void {
  feedback.notify(t("vue.workbench.sample.message_error"), "danger");
}

async function ask(): Promise<void> {
  const yes = await feedback.confirm({
    title: t("vue.workbench.sample.confirm_title"),
    question: t("vue.workbench.sample.confirm_question"),
    action: t("vue.workbench.sample.danger"),
    danger: true,
    preview: async () => [
      t("vue.workbench.sample.preview"),
      { label: t("vue.workbench.sample.schedule"), before: "0 3 * * *", after: "30 4 * * 1-5" },
    ],
  });
  feedback.notify(yes ? t("vue.workbench.sample.deleted") : t("vue.workbench.sample.kept"), "info");
}
</script>

<template>
  <div class="btn-list">
    <BButton variant="primary" @click="saved">
      {{ t("vue.workbench.sample.notify") }}
    </BButton>
    <BButton variant="outline-danger" @click="failed">
      {{ t("vue.workbench.sample.notify_error") }}
    </BButton>
    <BButton variant="danger" @click="ask">
      {{ t("vue.workbench.sample.ask") }}
    </BButton>
  </div>
</template>
