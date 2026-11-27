<script setup lang="ts">
// The services of the page "Connections" (UI-20, block `external-connections`): each with its purpose, where it is,
// how a call signs in, where its secret comes from, how far it is set up, and whether it answered its last check. The
// buttons only say what was asked; the page acts on them. `label` names a service; the page takes its text
// `status.connection_name.<name>`, the workbench names its demo services itself.
import { BButton } from "bootstrap-vue-next";
import StatusBadge from "../components/StatusBadge.vue";
import { vScrollable } from "../components/scrolling";
import { useTexts } from "../texts";
import { type Check, type Connection, answerOf, stateOf } from "./connections";

const props = defineProps<{
  connections: readonly Connection[];
  checks: Readonly<Record<string, Check>>;
  busy: boolean;
  label?: (name: string) => string;
}>();
const emit = defineEmits<{
  edit: [Connection];
  secret: [Connection];
  check: [Connection];
  forget: [Connection];
}>();

const { t } = useTexts();

function named(connection: Connection): string {
  if (connection.multiple) {
    return connection.name;
  }
  return props.label?.(connection.name) ?? t(`status.connection_name.${connection.name}`);
}

function details(connection: Connection): string {
  if (!connection.multiple) {
    return connection.purpose;
  }
  const need = props.label?.(connection.need) ?? t(`status.connection_name.${connection.need}`);
  return `${need} · ${connection.purpose}`;
}

function answer(connection: Connection): { tone: "success" | "danger"; label: string } | null {
  const answered = answerOf(props.checks[connection.name]);
  if (answered === null) {
    return null;
  }
  return answered.reachable
    ? { tone: "success", label: t("vue.connections.answers", { ms: answered.ms }) }
    : { tone: "danger", label: t("vue.connections.no_answer") };
}
</script>

<template>
  <div v-scrollable class="table-responsive">
    <table class="table card-table table-vcenter">
      <thead>
        <tr>
          <th scope="col">
            {{ t("vue.connections.service") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.address") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.sign_in") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.state_title") }}
          </th>
          <th scope="col">
            <span class="visually-hidden">{{ t("vue.users.actions") }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="connection in connections" :key="connection.name">
          <td>
            {{ named(connection) }}
            <div class="text-secondary small">
              {{ details(connection) }}
            </div>
          </td>
          <td>
            {{ connection.base_url ?? "–" }}
          </td>
          <td>
            <template v-if="connection.auth">
              {{ t(`connections.auth.${connection.auth}`) }}
              <div class="text-secondary small">
                {{ t(`connections.secret.${connection.secret}`) }}
              </div>
            </template>
            <template v-else>
              –
            </template>
          </td>
          <td>
            <StatusBadge
              :tone="stateOf(connection).tone"
              :label="t(`vue.connections.state.${stateOf(connection).key}`)"
            />
            <div v-if="answer(connection)" class="mt-1">
              <StatusBadge :tone="answer(connection)!.tone" :label="answer(connection)!.label" />
            </div>
          </td>
          <td class="text-end">
            <div class="btn-list justify-content-end">
              <BButton
                size="sm"
                variant="outline-primary"
                :disabled="busy"
                @click="emit('edit', connection)"
              >
                {{ t("vue.connections.edit") }}
              </BButton>
              <BButton
                v-if="connection.set_up && connection.auth !== 'none'"
                size="sm"
                variant="outline-primary"
                :disabled="busy"
                @click="emit('secret', connection)"
              >
                {{ t("vue.connections.set_secret") }}
              </BButton>
              <BButton
                size="sm"
                variant="outline-secondary"
                :disabled="busy || !connection.set_up"
                @click="emit('check', connection)"
              >
                {{ t("vue.connections.check") }}
              </BButton>
              <BButton
                v-if="connection.set_up"
                size="sm"
                variant="outline-danger"
                :disabled="busy"
                @click="emit('forget', connection)"
              >
                {{ t(connection.multiple ? "vue.connections.delete" : "vue.connections.forget") }}
              </BButton>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
