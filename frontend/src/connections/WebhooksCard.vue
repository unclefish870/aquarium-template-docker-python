<script setup lang="ts">
// The webhooks on the page "Connections" (UI-20, block `external-connections`): each with its address, its events and
// how its deliveries went, its export in the slot `actions` of the page; a new one with the events the program offers, whose secret the dialog shows once; a test
// event at once; and deleting. A webhook only sends; it opens no door into the program.
import { useQuery, useQueryCache } from "@pinia/colada";
import { Webhook } from "@lucide/vue";
import { BButton, BFormCheckboxGroup, BFormGroup, BFormInput, BModal } from "bootstrap-vue-next";
import { computed, reactive, ref, useId } from "vue";
import {
  commands,
  delWebhook,
  dirWebhook,
  keys,
  newWebhook,
  runWebhook,
} from "../api/generated";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { readAgain } from "../app/polling";
import EmptyState from "../components/EmptyState.vue";
import { useTexts } from "../texts";
import { emptyWebhook, type Webhook as Hook, type WebhookForm, webhookInput } from "./connections";
import WebhookTable from "./WebhookTable.vue";

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const list = useQuery({
  key: () => keys.dirWebhook({}),
  query: ({ signal }) => dirWebhook({}, { signal }),
});
const webhooks = computed(() => list.data.value?.webhooks ?? []);
const offered = computed(() => list.data.value?.offer.events ?? []);
const form = reactive<WebhookForm>(emptyWebhook());
const adding = ref(false);
const busy = ref(false);
const secret = ref<{ webhook: string; secret: string } | null>(null);
const kept = ref(false);

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_webhook"]);
}

async function create(): Promise<void> {
  const input = webhookInput(form, offered.value);
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.newWebhook,
      {
        title: t("vue.connections.new_webhook"),
        question: t("vue.connections.new_webhook_question", { webhook: input.name }),
        action: t("vue.connections.create"),
      },
      () => newWebhook(input),
    );
    if (report?.secret) {
      kept.value = false;
      secret.value = { webhook: report.webhook.name, secret: report.secret };
      Object.assign(form, emptyWebhook());
      adding.value = false;
      await refresh();
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

async function test(hook: Hook): Promise<void> {
  busy.value = true;
  try {
    await runWebhook({ name: hook.name });
    feedback.notify(t("webhooks.tested", { webhook: hook.name }));
    await refresh();
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

async function remove(hook: Hook): Promise<void> {
  const named = { webhook: hook.name };
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.delWebhook,
      {
        title: t("vue.connections.delete_title"),
        question: t("vue.connections.delete_question", named),
        action: t("vue.connections.delete"),
        danger: true,
      },
      (flags) => delWebhook({ name: hook.name, ...flags }),
      () => [t("webhooks.would_deleted", named)],
    );
    if (report !== null) {
      feedback.notify(t("webhooks.deleted", named));
      await refresh();
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="card">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.connections.webhooks") }}
      </h2>
      <div class="card-actions btn-list">
        <slot name="actions" />
        <BButton variant="primary" :disabled="adding" @click="adding = true">
          {{ t("vue.connections.new_webhook") }}
        </BButton>
      </div>
    </div>
    <div class="card-body">
      <p class="text-secondary mb-0">
        {{ t("vue.connections.webhooks_about") }}
      </p>
    </div>
    <form
      v-if="adding"
      class="card-body vstack gap-3"
      novalidate
      @submit.prevent="create"
    >
      <BFormGroup :label="t('vue.connections.webhook_name')" :label-for="`${id}-name`" class="mb-0">
        <BFormInput :id="`${id}-name`" v-model="form.name" autocomplete="off" />
      </BFormGroup>
      <BFormGroup :label="t('vue.connections.url')" :label-for="`${id}-url`" class="mb-0">
        <BFormInput
          :id="`${id}-url`"
          v-model="form.url"
          type="url"
          autocomplete="off"
        />
      </BFormGroup>
      <BFormGroup :label="t('vue.connections.events')" class="mb-0">
        <BFormCheckboxGroup
          v-model="form.events"
          :name="`${id}-events`"
          :options="offered"
          stacked
        />
      </BFormGroup>
      <div class="btn-list">
        <BButton type="submit" variant="primary" :disabled="busy">
          {{ t("vue.connections.create") }}
        </BButton>
        <BButton variant="outline-secondary" :disabled="busy" @click="adding = false">
          {{ t("vue.feedback.cancel") }}
        </BButton>
      </div>
    </form>
    <EmptyState v-if="webhooks.length === 0" :icon="Webhook" :title="t('webhooks.none')" />
    <WebhookTable
      v-else
      :webhooks="webhooks"
      :busy="busy"
      @test="test"
      @remove="remove"
    />
  </div>
  <BModal
    :model-value="secret !== null"
    :title="secret === null ? '' : t('vue.connections.secret_once_title', { webhook: secret.webhook })"
    centered
    no-close-on-backdrop
    no-close-on-esc
    no-header-close
  >
    <template v-if="secret !== null">
      <p>{{ t("webhooks.once") }}</p>
      <BFormInput
        :model-value="secret.secret"
        readonly
        :aria-label="t('vue.connections.secret_label')"
        class="mb-3"
      />
      <p class="text-secondary">
        {{ t("webhooks.verify") }}
      </p>
      <div class="form-check">
        <input
          :id="`${id}-kept`"
          v-model="kept"
          class="form-check-input"
          type="checkbox"
        >
        <label class="form-check-label" :for="`${id}-kept`">{{ t("vue.connections.kept") }}</label>
      </div>
    </template>
    <template #footer>
      <BButton variant="primary" :disabled="!kept" @click="secret = null">
        {{ t("vue.feedback.close") }}
      </BButton>
    </template>
  </BModal>
</template>
