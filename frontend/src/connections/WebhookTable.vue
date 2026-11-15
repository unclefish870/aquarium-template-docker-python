<script setup lang="ts">
// The webhooks of the page "Connections" (UI-20, block `external-connections`): each with its address, its events and
// how its deliveries went. The buttons only say what was asked; the card acts on them.
import { BButton } from "bootstrap-vue-next";
import StatusBadge from "../components/StatusBadge.vue";
import { vScrollable } from "../components/scrolling";
import { useTexts } from "../texts";
import type { Webhook } from "./connections";

defineProps<{ webhooks: readonly Webhook[]; busy: boolean }>();
const emit = defineEmits<{ test: [Webhook]; remove: [Webhook] }>();

const { t, format } = useTexts();
</script>

<template>
  <div v-scrollable class="table-responsive">
    <table class="table card-table table-vcenter">
      <thead>
        <tr>
          <th scope="col">
            {{ t("vue.connections.webhook_name") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.address") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.events") }}
          </th>
          <th scope="col">
            {{ t("vue.connections.deliveries") }}
          </th>
          <th scope="col">
            <span class="visually-hidden">{{ t("vue.users.actions") }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="hook in webhooks" :key="hook.name">
          <td>{{ hook.name }}</td>
          <td>
            {{ hook.url }}
            <div v-if="hook.without_tls" class="mt-1">
              <StatusBadge tone="warning" :label="t('vue.connections.state.without_tls')" />
            </div>
          </td>
          <td>{{ hook.events.join(", ") }}</td>
          <td>
            <StatusBadge
              v-if="hook.failed > 0"
              tone="danger"
              :label="t('vue.connections.failed_count', { count: hook.failed })"
              class="me-1"
            />
            <StatusBadge
              v-if="hook.waiting > 0"
              tone="warning"
              :label="t('vue.connections.waiting_count', { count: hook.waiting })"
            />
            <div v-if="hook.last_delivered" class="text-secondary small">
              <time :datetime="hook.last_delivered">{{ format(new Date(hook.last_delivered)) }}</time>
            </div>
          </td>
          <td class="text-end">
            <div class="btn-list justify-content-end">
              <BButton
                size="sm"
                variant="outline-secondary"
                :disabled="busy"
                @click="emit('test', hook)"
              >
                {{ t("vue.connections.test") }}
              </BButton>
              <BButton
                size="sm"
                variant="outline-danger"
                :disabled="busy"
                @click="emit('remove', hook)"
              >
                {{ t("vue.connections.delete") }}
              </BButton>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
