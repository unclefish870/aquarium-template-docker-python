<script setup lang="ts">
// The audit log (LOG-14), for administrators: every command that changed or deleted data, newest first, through
// every way, with who ran it, its arguments (secret ones masked), its result and each value it changed, before and
// after. Filtered by command, account, access from outside and way; polled, so that a change made elsewhere shows. The diff view of a long
// value brings CodeMirror, which loads only once an entry needs it.
import { History } from "@lucide/vue";
import { useQuery } from "@pinia/colada";
import { BAlert, BButton, BFormGroup, BFormInput, BFormSelect } from "bootstrap-vue-next";
import { computed, defineAsyncComponent, reactive, ref, useId } from "vue";
import { type DirAuditInput, dirAudit, exportAudit, keys } from "../../api/generated";
import EmptyState from "../../components/EmptyState.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import StatusBadge from "../../components/StatusBadge.vue";
import WordDiff from "../../components/WordDiff.vue";
import ExportButton from "../../transfer/ExportButton.vue";
import { argumentText, commandWords, long, origin, WAYS, type Way } from "../audit";
import PageHeader from "../frame/PageHeader.vue";
import { problem } from "../feedback";
import { usePolling } from "../polling";
import { useTexts } from "../session";

/** Entries a page shows; "more" asks for that many more. */
const PAGE = 50;
const DiffView = defineAsyncComponent(() => import("../../components/DiffView.vue"));

const { t, format } = useTexts();
const id = useId();
const limit = ref(PAGE);
const filter = reactive<{ command: string; user: string; access: string; via: Way | null }>({
  command: "",
  user: "",
  access: "",
  via: null,
});
// What the list shows; the export takes every row of it, without paging.
const shown = computed<DirAuditInput>(() => ({
  ...(filter.command.trim() === "" ? {} : { command: filter.command.trim() }),
  ...(filter.user.trim() === "" ? {} : { user: filter.user.trim() }),
  ...(filter.access.trim() === "" ? {} : { access: filter.access.trim() }), // aquarium:block external-access
  ...(filter.via === null ? {} : { via: filter.via }),
}));
const input = computed<DirAuditInput>(() => ({ limit: limit.value, ...shown.value }));
const list = useQuery({
  key: computed(() => keys.dirAudit(input.value)),
  query: ({ signal }) => dirAudit(input.value, { signal }),
});
usePolling(list);
const entries = computed(() => list.data.value?.entries ?? []);
const ways = computed(() => [
  { value: null, text: t("vue.audit.every_way") },
  ...WAYS.map((way) => ({ value: way, text: t(`vue.audit.ways.${way}`) })),
]);
</script>

<template>
  <PageHeader :title="t('vue.audit.title')">
    <template #actions>
      <ExportButton :export="exportAudit" :input="shown" />
    </template>
  </PageHeader>
  <form class="row g-3 align-items-end mb-3" @submit.prevent>
    <BFormGroup :label="t('vue.audit.command')" :label-for="`${id}-command`" class="col-sm-6 col-md-4">
      <BFormInput :id="`${id}-command`" v-model.lazy="filter.command" :placeholder="t('vue.audit.command_example')" />
    </BFormGroup>
    <BFormGroup :label="t('vue.audit.user')" :label-for="`${id}-user`" class="col-sm-6 col-md-4">
      <BFormInput :id="`${id}-user`" v-model.lazy="filter.user" autocomplete="off" />
    </BFormGroup>
    <!-- aquarium:begin block external-access -->
    <BFormGroup :label="t('vue.audit.access')" :label-for="`${id}-access`" class="col-sm-6 col-md-4">
      <BFormInput :id="`${id}-access`" v-model.lazy="filter.access" autocomplete="off" />
    </BFormGroup>
    <!-- aquarium:end block external-access -->
    <BFormGroup :label="t('vue.audit.way')" :label-for="`${id}-way`" class="col-sm-6 col-md-4">
      <BFormSelect :id="`${id}-way`" v-model="filter.via" :options="ways" />
    </BFormGroup>
  </form>
  <BAlert v-if="list.error.value !== null" :model-value="true" variant="danger">
    {{ t("vue.audit.failed") }} {{ problem(list.error.value, t) }}
  </BAlert>
  <SkeletonLines v-if="list.isPending.value" :widths="[8, 6, 7]" />
  <div v-else class="card">
    <EmptyState v-if="entries.length === 0" :icon="History" :title="t('audit.none')" />
    <ul v-else class="list-group list-group-flush">
      <li v-for="entry in entries" :key="entry.id" class="list-group-item">
        <div class="d-flex flex-wrap align-items-center gap-2">
          <strong>{{ commandWords(entry.command) }}</strong>
          <StatusBadge
            :tone="entry.exit_code === 0 ? 'success' : 'danger'"
            :label="
              entry.exit_code === 0
                ? t('audit.ok')
                : t('audit.failed', { code: entry.exit_code, error: entry.error ?? '' })
            "
          />
          <span class="text-secondary ms-auto">
            {{ origin(entry, t, format) }}
          </span>
        </div>
        <p v-if="argumentText(entry) !== ''" class="mb-0 mt-1">
          <code>{{ argumentText(entry) }}</code>
        </p>
        <dl v-if="entry.changes.length > 0" class="mt-2 mb-0">
          <template v-for="change in entry.changes" :key="change.subject">
            <dt class="text-secondary">
              {{ change.subject }}
            </dt>
            <dd class="mb-2">
              <DiffView v-if="long(change)" :before="change.before ?? ''" :after="change.after ?? ''" />
              <template v-else-if="change.before === null">
                {{ t("vue.audit.created", { value: change.after ?? "" }) }}
              </template>
              <template v-else-if="change.after === null">
                {{ t("vue.audit.removed", { value: change.before }) }}
              </template>
              <WordDiff v-else :before="change.before" :after="change.after" />
            </dd>
          </template>
        </dl>
      </li>
    </ul>
    <div v-if="list.data.value?.next" class="card-footer">
      <BButton variant="outline-secondary" @click="limit += PAGE">
        {{ t("vue.audit.more") }}
      </BButton>
    </div>
  </div>
</template>
