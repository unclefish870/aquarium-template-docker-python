<script setup lang="ts">
// The page "Connections" of the administration (UI-20, block `external-connections`): every service the program
// calls, with where it is, how a call signs in, where its secret comes from and whether it answers now, and the
// webhooks below. Needs marked `multiple` accept named connections created here (`new connection`). Setting an
// address or a secret asks for the signed-in user's password first (`reauthenticate`); a secret is only ever sent,
// never shown.
import { useQuery, useQueryCache } from "@pinia/colada";
import { Cable } from "@lucide/vue";
import { BAlert, BButton } from "bootstrap-vue-next";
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
const offeredNeeds = computed(() => list.data.value?.offer.needs ?? []);
// Named connections of a need this version no longer offers: never called, `del connection` removes them.
const orphaned = computed(() => list.data.value?.offer.orphaned ?? []);
const editing = ref<{ connection: Connection; secret: boolean } | null>(null);
const creating = ref(false);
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
  const instance = connection.multiple;
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.delConnection,
      {
        title: t(instance ? "vue.connections.delete_connection_title" : "vue.connections.forget_title"),
        question: t(instance ? "vue.connections.delete_connection_question" : "vue.connections.forget_question", named),
        action: t(instance ? "vue.connections.delete" : "vue.connections.forget"),
        danger: true,
      },
      (flags) => delConnection({ name: connection.name, ...flags }),
      () => [t(instance ? "connections.would_deleted_instance" : "connections.would_deleted", named)],
    );
    if (report !== null) {
      feedback.notify(t(instance ? "connections.deleted_instance" : "connections.deleted", named));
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
  creating.value = false;
  await refresh();
}

function cancel(): void {
  editing.value = null;
  creating.value = false;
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
  <BAlert v-if="orphaned.length > 0" :model-value="true" variant="warning">
    {{ t("connections.orphaned", { connections: orphaned.join(", ") }) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[7, 6, 5]" />
  <div v-else class="card mb-4">
    <div class="card-header">
      <h2 class="card-title">
        {{ t("vue.connections.services") }}
      </h2>
      <div v-if="offeredNeeds.length > 0" class="card-actions">
        <BButton variant="primary" :disabled="busy" @click="creating = true">
          {{ t("vue.connections.new_connection") }}
        </BButton>
      </div>
    </div>
    <EmptyState
      v-if="connections.length === 0"
      :icon="Cable"
      :title="t(offeredNeeds.length > 0 ? 'connections.none_set_up' : 'connections.none')"
    />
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
    :needs="offeredNeeds"
    :creating="creating"
    @saved="saved"
    @cancel="cancel"
  />
</template>
