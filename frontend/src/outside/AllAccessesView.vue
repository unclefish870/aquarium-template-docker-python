<script setup lang="ts">
// The accesses from outside of every user (UI-18, SEC-09, block `external-access`), a page of the administration:
// the list with the column of the user, filtered by one, and revoking. Nobody creates an access for another user
// here, an administrator neither, since they would hold that user's token; each creates their own on their profile.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import { type DirAccessInput, dirAccess, exportAccess, keys } from "../api/generated";
import PageHeader from "../app/frame/PageHeader.vue";
import { problem } from "../app/feedback";
import { readAgain } from "../app/polling";
import { useTexts } from "../app/session";
import SkeletonLines from "../components/SkeletonLines.vue";
import ExportButton from "../transfer/ExportButton.vue";
import AccessTable from "./AccessTable.vue";
import HttpsWarning from "./HttpsWarning.vue";

/** Accesses a page shows; "more" asks for that many more. */
const PAGE = 100;

const { t } = useTexts();
const id = useId();
const cache = useQueryCache();
const user = ref("");
const limit = ref(PAGE);
// What the list shows; the export takes every row of it, without paging.
const shown = computed<DirAccessInput>(() => (user.value.trim() === "" ? {} : { user: user.value.trim() }));
const input = computed<DirAccessInput>(() => ({ ...shown.value, limit: limit.value }));
const list = useQuery({
  key: () => keys.dirAccess(input.value),
  query: ({ signal }) => dirAccess(input.value, { signal }),
});
const accesses = computed(() => list.data.value?.accesses ?? []);

async function refresh(): Promise<void> {
  await readAgain(cache, ["api", "dir_access"]);
}
</script>

<template>
  <PageHeader :title="t('vue.accesses.all_title')">
    <template #actions>
      <ExportButton :export="exportAccess" :input="shown" />
    </template>
  </PageHeader>
  <HttpsWarning />
  <p class="text-secondary">
    {{ t("vue.accesses.all_about") }}
  </p>
  <form class="row g-3 align-items-end mb-3" @submit.prevent>
    <BFormGroup :label="t('vue.accesses.user')" :label-for="`${id}-user`" class="col-sm-6 col-md-4">
      <BFormInput :id="`${id}-user`" v-model.lazy="user" autocomplete="off" />
    </BFormGroup>
  </form>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.accesses.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[7, 6, 5]" />
  <div v-else class="card">
    <AccessTable :accesses="accesses" users @revoked="refresh" />
    <div v-if="list.data.value?.next" class="card-footer">
      <BButton variant="outline-secondary" @click="limit += PAGE">
        {{ t("vue.accesses.more") }}
      </BButton>
    </div>
  </div>
</template>
