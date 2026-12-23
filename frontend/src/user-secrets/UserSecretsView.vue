<script setup lang="ts">
// What the signed-in user stored to sign in at other services (SEC-05, block `user-secrets`), a page of the profile and
// back to it: every entry the program asks for, stored, replaced and removed here. Every user has only their own,
// administrators too, and no page ever shows a stored secret.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import { commands, delUserSecret, exportUserSecret } from "../api/generated";
import { problem, runConfirmed, useFeedback } from "../app/feedback";
import PageHeader from "../app/frame/PageHeader.vue";
import { readAgain } from "../app/polling";
import { useTexts } from "../app/session";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import UserSecretForm from "./UserSecretForm.vue";
import UserSecretTable from "./UserSecretTable.vue";
import { type Label, type UserSecret, userSecretsQuery } from "./user-secrets";

const { t } = useTexts();
const cache = useQueryCache();
const feedback = useFeedback();
const list = useQuery(userSecretsQuery);
const secrets = computed(() => list.data.value?.secrets ?? []);
const storing = ref<UserSecret | null>(null);
const busy = ref(false);

/** The program's texts for an entry; one it no longer asks for has only its name. */
function label(secret: UserSecret): Label {
  return secret.state === "unused"
    ? { name: secret.name, purpose: t("vue.user_secrets.unused_help") }
    : {
        name: t(`user_secrets.name.${secret.name}`),
        purpose: t(`user_secrets.purpose.${secret.name}`),
      };
}

async function refresh(): Promise<void> {
  storing.value = null;
  await readAgain(cache, ["api", "dir_user-secret"]);
}

async function remove(secret: UserSecret): Promise<void> {
  const { name } = label(secret);
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.delUserSecret,
      {
        title: t("vue.user_secrets.remove_title"),
        question: t("vue.user_secrets.remove_question", { name }),
        action: t("vue.user_secrets.remove"),
        danger: true,
      },
      (flags) => delUserSecret({ name: secret.name, ...flags }),
      (planned) => [t("user_secrets.would_removed", { name, user: planned.user })],
    );
    if (report !== null) {
      feedback.notify(t("user_secrets.removed", { name, user: report.user }));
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
  <PageHeader :title="t('vue.user_secrets.title')" :pretitle="list.data.value?.user">
    <template v-if="secrets.length > 0" #actions>
      <ExportButton :export="exportUserSecret" :input="{}" />
    </template>
  </PageHeader>
  <p class="text-secondary">
    {{ t("vue.user_secrets.about") }}
  </p>
  <UserSecretForm
    v-if="storing"
    :key="storing.name"
    class="mb-3"
    :secret="storing"
    :label="label(storing)"
    @stored="refresh"
    @cancel="storing = null"
  />
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.user_secrets.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[7, 6, 5]" />
  <div v-else class="card">
    <UserSecretTable
      :secrets="secrets"
      :busy="busy"
      :label="label"
      @store="storing = $event"
      @remove="remove"
    />
  </div>
</template>
