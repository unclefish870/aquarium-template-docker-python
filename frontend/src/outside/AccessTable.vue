<script setup lang="ts">
// The accesses as a table (UI-18, SEC-09, block `external-access`): name, kind (an MCP connection with the host its
// client came by, the whole address in its title), role, created, last used and when it expires, each day with its time in the title, "never" as
// plain as an expiry and an expired one marked; never a token. With the column of the user for the administration,
// which revokes the access of whoever it belongs to. Revoking asks with the dry run and the signed-in user's password
// first (`confirm`, `reauthenticate`).
import { Plug } from "@lucide/vue";
import { BButton } from "bootstrap-vue-next";
import { ref } from "vue";
import { commands, delAccess } from "../api/generated";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import EmptyState from "../components/EmptyState.vue";
import StatusBadge from "../components/StatusBadge.vue";
import { vScrollable } from "../components/scrolling";
import { useTexts } from "../texts";
import { type Access, dayOf, originHost } from "./accesses";

const props = defineProps<{ accesses: readonly Access[]; users?: boolean }>();
const emit = defineEmits<{ revoked: [] }>();

const { t, format, language } = useTexts();
const feedback = useFeedback();
const busy = ref(false);

async function revoke(access: Access): Promise<void> {
  const whose = { access: access.name, user: access.user };
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.delAccess,
      {
        title: t("vue.accesses.revoke_title"),
        question: t("vue.accesses.revoke_question", whose),
        action: t("vue.accesses.revoke"),
        danger: true,
      },
      (flags) => delAccess({ name: access.name, ...(props.users ? { user: access.user } : {}), ...flags }),
      () => [t("accesses.would_deleted", whose)],
    );
    if (report !== null) {
      feedback.notify(t("accesses.deleted", whose));
      emit("revoked");
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <EmptyState v-if="accesses.length === 0" :icon="Plug" :title="t('accesses.none')" />
  <div v-else v-scrollable class="table-responsive">
    <table class="table card-table table-vcenter table-nowrap">
      <thead>
        <tr>
          <th v-if="users" scope="col">
            {{ t("vue.accesses.user") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.name") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.kind") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.role") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.created") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.last_used") }}
          </th>
          <th scope="col">
            {{ t("vue.accesses.expiry") }}
          </th>
          <th scope="col">
            <span class="visually-hidden">{{ t("vue.users.actions") }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="access in accesses" :key="`${access.user}/${access.name}`">
          <td v-if="users">
            {{ access.user }}
          </td>
          <td>
            {{ access.name }}
          </td>
          <td>
            {{ t(`vue.accesses.kind_${access.kind}`) }}
            <div v-if="access.origin" class="text-secondary small" :title="access.origin">
              {{ originHost(access.origin) }}
            </div>
          </td>
          <td>{{ access.role }}</td>
          <td>
            <time :datetime="access.created" :title="format(new Date(access.created))">
              {{ dayOf(language, access.created) }}
            </time>
          </td>
          <td>
            <time v-if="access.last_used" :datetime="access.last_used" :title="format(new Date(access.last_used))">
              {{ dayOf(language, access.last_used) }}
            </time>
            <template v-else>
              {{ t("accesses.unused") }}
            </template>
          </td>
          <td>
            <StatusBadge v-if="access.expires === null" tone="warning" :label="t('accesses.never')" />
            <template v-else>
              <StatusBadge
                v-if="access.expired"
                tone="danger"
                :label="t('vue.accesses.expired')"
                class="me-1"
              />
              <time :datetime="access.expires" :title="format(new Date(access.expires))">
                {{ dayOf(language, access.expires) }}
              </time>
            </template>
          </td>
          <td class="text-end">
            <BButton
              size="sm"
              variant="outline-danger"
              :disabled="busy"
              :aria-label="t('vue.accesses.revoke_one', { access: access.name })"
              @click="revoke(access)"
            >
              {{ t("vue.accesses.revoke") }}
            </BButton>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
