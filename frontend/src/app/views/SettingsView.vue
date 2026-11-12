<script setup lang="ts">
// The settings users change (UI-08, FMT-10), for administrators: the page builds its fields from the definition the
// server makes from settings.xml, for the program, a role or an account, as `set`, `set --role` and `set --user` do.
// Each value says where it comes from; one stored for the subject can go back to the inherited one, and one that
// applies only when another setting has a value is inactive otherwise. Changes send the
// version they were read at; one made meanwhile elsewhere is a 412 with "changed in the meantime". The message of a
// change offers to undo it: the value stored before comes back, or the inherited one when none was stored. Beside, the
// settings as a JSON document in /data/exports (module `transfer`): export, which downloads it too, and import of an
// uploaded one or one already there, after a dry run that shows every change.
import { useQuery, useQueryCache } from "@pinia/colada";
import { BAlert, BButton, BFormGroup, BFormInput } from "bootstrap-vue-next";
import { computed, ref, useId } from "vue";
import {
  CSRF_COOKIE,
  commands,
  dirUser,
  exportSetting,
  importSetting,
  keys,
  set,
  setRead,
} from "../../api/generated";
import { ApiError } from "../../api/http";
import ComboBox, { type ComboOption } from "../../components/ComboBox.vue";
import SettingField from "../../components/SettingField.vue";
import SkeletonLines from "../../components/SkeletonLines.vue";
import UploadZone from "../../transfer/UploadZone.vue";
import { saveDownload } from "../../transfer/upload";
import PageHeader from "../frame/PageHeader.vue";
import { problem, runConfirmed, useFeedback } from "../feedback";
import { readAgain } from "../polling";
import { useTexts } from "../session";
import {
  applies,
  definitionQuery,
  type Entry,
  groupsFor,
  importLines,
  type Setting,
  type Subject,
  storedHere,
  subjectArguments,
} from "../settings";
import { tellTabs } from "../tabs";

const { t } = useTexts();
const id = useId();
const feedback = useFeedback();
const cache = useQueryCache();
const definition = useQuery(definitionQuery);
const accounts = useQuery({
  key: keys.dirUser({}),
  query: ({ signal }) => dirUser({}, { signal }),
});

/** The subject as one value of the combo box: `system:`, `role:<role>` or `user:<account>`. */
const chosen = ref("system:");
const subject = computed<Subject>(() => {
  const [scope, ...name] = chosen.value.split(":");
  return { scope: scope as Subject["scope"], name: name.join(":") };
});
const subjects = computed<ComboOption[]>(() => [
  { value: "system:", text: t("vue.settings.program") },
  ...(definition.data.value?.roles ?? []).map((role) => ({
    value: `role:${role}`,
    text: t("vue.settings.role", { role }),
  })),
  ...(accounts.data.value?.accounts ?? []).map((account) => ({
    value: `user:${account.name}`,
    text: t("vue.settings.account", { name: account.name }),
  })),
]);

const values = useQuery({
  key: () => keys.setRead(subjectArguments(subject.value)),
  query: ({ signal }) => setRead(subjectArguments(subject.value), { signal }),
});
// Each group with its settings and their values; a setting the answer lacks is left out.
const groups = computed(() => {
  const found = new Map((values.data.value?.entries ?? []).map((entry) => [entry.key, entry]));
  const current = new Map([...found].map(([key, entry]) => [key, entry.value]));
  const all = definition.data.value === undefined ? [] : groupsFor(definition.data.value, subject.value.scope);
  return all.map((group) => ({
    ...group,
    rows: group.settings.flatMap((setting) => {
      const entry = found.get(setting.key);
      return entry === undefined ? [] : [{ setting, entry, inactive: !applies(setting, current) }];
    }),
  }));
});
const busy = ref(false);

async function refresh(): Promise<void> {
  // An administrator's own theme or language: the frame follows, in the other tabs too.
  await readAgain(cache, ["api", "set_read"], keys.session());
  tellTabs({ kind: "preferences" });
}

// The server's refusal of a value, shown at its field (in the code editor as a mark) until the next change.
const refused = ref<Record<string, string>>({});

async function change(setting: Setting, value: string | null): Promise<void> {
  busy.value = true;
  refused.value = {};
  const at = subject.value;
  try {
    const report = await set(
      { key: setting.key, ...(value === null ? { reset: true } : { value }), ...subjectArguments(at) },
      { ifMatch: values.data.value?.version },
    );
    const saved = t("vue.settings.saved", { key: setting.key });
    const before = report.before.find((entry) => entry.key === setting.key);
    feedback.notify(
      setting.restart ? `${saved} ${t("vue.settings.restart")}` : saved,
      "success",
      report.changed && before !== undefined ? () => restore(setting, at, before, report.version) : undefined,
    );
  } catch (error) {
    const changed = error instanceof ApiError && error.status === 412;
    if (error instanceof ApiError && error.status === 400 && error.report !== null) {
      refused.value = { [setting.key]: error.report.message };
    } else {
      feedback.notify(changed ? t("vue.form.changed") : problem(error, t), changed ? "warning" : "danger");
    }
  } finally {
    busy.value = false;
    await refresh();
  }
}

/** Undoes a change: the value stored for the subject before, or none, so that it inherits again. */
async function restore(setting: Setting, at: Subject, before: Entry, version: number): Promise<string> {
  try {
    await set(
      {
        key: setting.key,
        ...(storedHere(before, at.scope) ? { value: before.value } : { reset: true }),
        ...subjectArguments(at),
      },
      { ifMatch: version },
    );
  } finally {
    await refresh();
  }
  return t("vue.settings.undone", { key: setting.key });
}

// The purpose of `transfer` that takes and gives the documents in /data/exports.
const DOCUMENT = "setting";

async function exportAll(): Promise<void> {
  busy.value = true;
  try {
    const report = await exportSetting({});
    feedback.notify(t("settings.exported", { values: report.values, file: report.file }));
    saveDownload(DOCUMENT, report.name);
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
  }
}

const document = ref("");

/** Imports a document in /data/exports after a dry run that shows every change. */
async function importDocument(name: string): Promise<void> {
  if (name === "") {
    return;
  }
  busy.value = true;
  try {
    const report = await runConfirmed(
      commands.importSetting,
      {
        title: t("vue.settings.import_title"),
        question: t("vue.settings.import_question", { name }),
        action: t("vue.settings.import"),
      },
      (flags) => importSetting({ name, ...flags }),
      (dryRun) => importLines(dryRun, t),
    );
    if (report !== null) {
      feedback.notify(t("settings.imported", { values: report.values, file: report.file }));
      document.value = "";
    }
  } catch (error) {
    feedback.notify(problem(error, t), "danger");
  } finally {
    busy.value = false;
    await refresh();
  }
}

// An uploaded document is stored in /data/exports, under its own name or a free one; the import takes it from there.
function uploaded(result: Record<string, string>): void {
  const name = result[DOCUMENT];
  if (name !== undefined) {
    void importDocument(name);
  }
}
</script>

<template>
  <PageHeader :title="t('vue.settings.title')" :pretitle="t('vue.settings.pretitle')" />
  <div class="row row-cards">
    <div class="col-lg-8 vstack gap-3">
      <div class="card">
        <div class="card-body">
          <BFormGroup
            :label="t('vue.settings.subject')"
            :label-for="`${id}-subject`"
            :description="t('vue.settings.subject_help')"
            class="mb-0"
          >
            <ComboBox :id="`${id}-subject`" v-model="chosen" :options="subjects" />
          </BFormGroup>
        </div>
      </div>
      <BAlert v-if="definition.error.value !== null || values.error.value !== null" :model-value="true" variant="danger">
        {{ t("vue.settings.failed") }} {{ problem(definition.error.value ?? values.error.value, t) }}
      </BAlert>
      <SkeletonLines v-if="definition.isPending.value || values.isPending.value" :widths="[8, 6, 7]" />
      <template v-else>
        <section v-for="group in groups" :key="group.name" class="card">
          <div class="card-header">
            <h2 class="card-title">
              {{ t(group.label) }}
            </h2>
          </div>
          <ul class="list-group list-group-flush">
            <li v-for="{ setting, entry, inactive } in group.rows" :key="setting.key" class="list-group-item">
              <SettingField
                :setting="setting"
                :entry="entry"
                :inactive="inactive"
                :scope="subject.scope"
                :busy="busy"
                :refused="refused[setting.key] ?? null"
                @save="(value) => change(setting, value)"
                @inherit="change(setting, null)"
              />
            </li>
          </ul>
        </section>
      </template>
    </div>
    <div class="col-lg-4">
      <section class="card">
        <div class="card-header">
          <h2 class="card-title">
            {{ t("vue.settings.document") }}
          </h2>
        </div>
        <div class="card-body vstack gap-3">
          <p class="mb-0">
            {{ t("vue.settings.document_help") }}
          </p>
          <div>
            <BButton variant="outline-primary" :disabled="busy" @click="exportAll">
              {{ t("vue.settings.export") }}
            </BButton>
          </div>
          <UploadZone
            :purpose="DOCUMENT"
            :csrf-cookie="CSRF_COOKIE"
            :label="t('vue.settings.upload')"
            :hint="t('vue.settings.upload_hint')"
            accept=".json"
            :disabled="busy"
            @done="uploaded"
          />
          <form novalidate @submit.prevent="importDocument(document.trim())">
            <BFormGroup
              :label="t('vue.settings.import_name')"
              :label-for="`${id}-document`"
              :description="t('vue.settings.import_help')"
            >
              <BFormInput
                :id="`${id}-document`"
                v-model="document"
                class="code-input"
                placeholder="settings.json"
              />
            </BFormGroup>
            <BButton type="submit" variant="outline-primary" :disabled="busy || document.trim() === ''">
              {{ t("vue.settings.import") }} …
            </BButton>
          </form>
        </div>
      </section>
      <p class="text-secondary small mt-3">
        {{ t("vue.settings.cli") }} <code>set</code>, <code>export setting</code>, <code>import setting</code>
      </p>
    </div>
  </div>
</template>
