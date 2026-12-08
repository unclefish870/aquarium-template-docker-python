<script setup lang="ts">
// The signed-in user's accesses from outside (UI-18, SEC-09, block `external-access`), a page of the profile and back
// to it: the list, a new access with its role and expiry, the token once in a dialog, revoking. Every user has only
// their own here, administrators too; the administration lists those of every user. Without HTTPS the page warns first.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton } from "bootstrap-vue-next";
import { computed, ref } from "vue";
import { type AccessReport, dirAccess, exportAccess, keys } from "../api/generated";
import PageHeader from "../app/frame/PageHeader.vue";
import { problem } from "../app/feedback";
import { readAgain } from "../app/polling";
import { sessionQuery, useTexts } from "../app/session";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import AccessForm from "./AccessForm.vue";
import AccessSecret from "./AccessSecret.vue";
import AccessTable from "./AccessTable.vue";
import HttpsWarning from "./HttpsWarning.vue";

/** Accesses a page shows; "more" asks for that many more. */
const PAGE = 100;

const { t } = useTexts();
const cache = useQueryCache();
const session = useQuery(sessionQuery);
const own = computed(() => ({ user: session.data.value?.account?.name ?? "" }));
const limit = ref(PAGE);
const input = computed(() => ({ ...own.value, limit: limit.value }));
const list = useQuery({
  key: () => keys.dirAccess(input.value),
  query: ({ signal }) => dirAccess(input.value, { signal }),
  enabled: () => own.value.user !== "",
});
const accesses = computed(() => list.data.value?.accesses ?? []);
const offer = computed(() => list.data.value?.offer);
const adding = ref(false);
const created = ref<AccessReport | null>(null);

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_access"]);
}

async function shown(report: AccessReport): Promise<void> {
  adding.value = false;
  created.value = report;
  await refresh();
}
</script>

<template>
  <PageHeader :title="t('vue.accesses.title')" :pretitle="own.user">
    <template v-if="!adding" #actions>
      <ExportButton :export="exportAccess" :input="own" />
      <BButton variant="primary" @click="adding = true">
        {{ t("vue.accesses.new") }}
      </BButton>
    </template>
  </PageHeader>
  <HttpsWarning />
  <p class="text-secondary">
    {{ t("vue.accesses.about") }}
  </p>
  <AccessForm
    v-if="adding"
    class="mb-3"
    :offer="offer"
    @created="shown"
    @cancel="adding = false"
  />
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.accesses.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[7, 6, 5]" />
  <div v-else class="card">
    <AccessTable :accesses="accesses" @revoked="refresh" />
    <div v-if="list.data.value?.next" class="card-footer">
      <BButton variant="outline-secondary" @click="limit += PAGE">
        {{ t("vue.accesses.more") }}
      </BButton>
    </div>
  </div>
  <AccessSecret :report="created" @close="created = null" />
</template>
