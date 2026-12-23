<script setup lang="ts">
// The entries as a table (SEC-05, block `user-secrets`): what each is for, how far it is, the login name and the day it
// was stored; never a secret, only that it is there. The buttons say what was asked; the page acts on them. `label`
// names an entry: the page takes the program's texts, the workbench names its demo entries itself.
import { KeyRound } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import EmptyState from "../components/EmptyState.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { vScrollable } from "../components/scrolling";
import { useTexts } from "../texts";
import { type Label, storable, TONES, type UserSecret } from "./user-secrets";

defineProps<{
  secrets: readonly UserSecret[];
  busy: boolean;
  label: (secret: UserSecret) => Label;
}>();
const emit = defineEmits<{ store: [UserSecret]; remove: [UserSecret] }>();

const { t, format } = useTexts();
</script>

<template>
  <EmptyState v-if="secrets.length === 0" :icon="KeyRound" :title="t('user_secrets.none')" />
  <div v-else v-scrollable class="table-responsive">
    <table class="table card-table table-vcenter">
      <thead>
        <tr>
          <th scope="col">
            {{ t("vue.connections.service") }}
          </th>
          <th scope="col">
            {{ t("vue.user_secrets.login") }}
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
        <tr v-for="secret in secrets" :key="secret.name">
          <td>
            {{ label(secret).name }}
            <div class="text-secondary small">
              {{ label(secret).purpose }}
            </div>
          </td>
          <td>{{ secret.login ?? "–" }}</td>
          <td>
            <StatusBadge :tone="TONES[secret.state]" :label="t(`vue.user_secrets.state.${secret.state}`)" />
            <div v-if="secret.changed" class="text-secondary small">
              {{ t("vue.user_secrets.changed", { time: format(new Date(secret.changed)) }) }}
            </div>
            <div v-if="secret.state === 'unreadable'" class="text-secondary small">
              {{ t("vue.user_secrets.unreadable_help") }}
            </div>
          </td>
          <td class="text-end">
            <div class="btn-list justify-content-end">
              <BButton
                v-if="storable(secret)"
                size="sm"
                variant="outline-primary"
                :disabled="busy"
                :aria-label="
                  t(secret.changed ? 'vue.user_secrets.replace_one' : 'vue.user_secrets.add_one', {
                    name: label(secret).name,
                  })
                "
                @click="emit('store', secret)"
              >
                {{ t(secret.changed ? "vue.user_secrets.replace" : "vue.user_secrets.add") }}
              </BButton>
              <BButton
                v-if="secret.changed"
                size="sm"
                variant="outline-danger"
                :disabled="busy"
                :aria-label="t('vue.user_secrets.remove_one', { name: label(secret).name })"
                @click="emit('remove', secret)"
              >
                {{ t("vue.user_secrets.remove") }}
              </BButton>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
