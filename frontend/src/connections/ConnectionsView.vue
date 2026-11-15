<script setup lang="ts">
// The page "Connections" of the administration (UI-20, block `external-connections`): every service the program
// calls, with where it is, how a call signs in, where its secret comes from and whether it answers now, and the
// webhooks below. Setting an address or a secret asks for the own password first (`reauthenticate`); a secret is
// only ever sent, never shown.
import { useQuery, useQueryCache } from "@pinia/colada";
import { Cable } from "@lucide/vue";
import { BAlert } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import {
  type ConnectionCheck,
  commands,
  delConnection,
  dirConnection,
  exportConnection,
  exportWebhook,
  keys,
  typeConnection,
} from "../api/generated";
import PageHeader from "../app/frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import { readAgain } from "../app/polling";
import { useTexts } from "../app/session";
import EmptyState from "../components/EmptyState.vue";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import ConnectionEdit from "./ConnectionEdit.vue";
import ConnectionTable from "./ConnectionTable.vue";
import type { Connection } from "./connections";
import WebhooksCard from "./WebhooksCard.vue";

const { t } = useTexts();
const feedback = useFeedback();
const cache = useQueryCache();
const list = useQuery({
  key: () => keys.dirConnection({}),
  query: ({ signal }) => dirConnection({}, { signal }),
});
const connections = computed(() => list.data.value?.connections ?? []);
const editing = ref<{ connection: Connection; secret: boolean } | null>(null);
const checks = ref<Record<string, ConnectionCheck>>({});
const busy = ref(false);

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_connection"]);
}

async function check(connection: Connection): Promise<void> {
  busy.value = true;
  try {
    checks.value = { ...checks.value, [connection.name]: await typeConnection({ name: connection.name }) };
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

async function forget(connection: Connection): Promise<void> {
  const named = { connection: connection.name };
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.delConnection,
      {
        title: t("vue.connections.forget_title"),
        question: t("vue.connections.forget_question", named),
        action: t("vue.connections.forget"),
        danger: true,
      },
      (flags) => delConnection({ name: connection.name, ...flags }),
      () => [t("connections.would_deleted", named)],
    );
    if (report !== null) {
      feedback.notify(t("connections.deleted", named));
      await refresh();
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

async function saved(): Promise<void> {
  editing.value = null;
  await refresh();
}
</script>

<template>
  <PageHeader :title="t('vue.connections.title')">
    <template #actions>
      <ExportButton :export="exportConnection" :input="{}" />
    </template>
  </PageHeader>
  <p class="text-secondary">
    {{ t("vue.connections.about") }}
  </p>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.connections.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[7, 6, 5]" />
  <div v-else class="card mb-4">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.connections.services") }}
      </h2>
    </div>
    <EmptyState v-if="connections.length === 0" :icon="Cable" :title="t('connections.none')" />
    <ConnectionTable
      v-else
      :connections="connections"
      :checks="checks"
      :busy="busy"
      @edit="editing = { connection: $event, secret: false }"
      @secret="editing = { connection: $event, secret: true }"
      @check="check"
      @forget="forget"
    />
  </div>
  <WebhooksCard>
    <template #actions>
      <ExportButton small :export="exportWebhook" :input="{}" />
    </template>
  </WebhooksCard>
  <ConnectionEdit
    :connection="editing?.connection ?? null"
    :secret="editing?.secret ?? false"
    @saved="saved"
    @cancel="editing = null"
  />
</template>
