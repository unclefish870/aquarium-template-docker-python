<script setup lang="ts">
// A setting as the settings page shows it (FMT-10): its widget from the definition, here a text with a pattern, a
// choice, a decimal number with its step and unit, a list of choices, a list of texts and the widget `code` with its
// language in the editor; where the value comes from below it.
import { reactive } from "vue";
import type { Entry, Setting } from "../../app/settings";
import SettingField from "../../components/SettingField.vue";
import { useTexts } from "../../app/session";

const { t } = useTexts();

function setting(key: string, name: string, widget: Setting["widget"], extra: Partial<Setting> = {}): Setting {
  return {
    key,
    group: "workbench",
    type: "string",
    default: "",
    scopes: ["system"],
    change: "admin",
    label: t(`vue.workbench.sample.setting_${name}`),
    help: t("vue.workbench.sample.hint"),
    widget,
    restart: false,
    environment: null,
    minimum: null,
    maximum: null,
    step: null,
    pattern: null,
    choices: [],
    language: null,
    multiple: false,
    unit: null,
    enabled_when: null,
    ...extra,
  };
}

const settings: Setting[] = [
  setting("workbench.host", "text", "text", { default: "localhost", pattern: "[a-z0-9.-]+" }),
  setting("workbench.level", "select", "select", {
    type: "enum",
    default: "info",
    choices: ["debug", "info", "warning"],
  }),
  setting("workbench.share", "number", "number", {
    type: "float",
    default: "0.75",
    minimum: 0,
    maximum: 1,
    step: 0.05,
    unit: "settings.unit.gb",
  }),
  setting("workbench.kinds", "choices", "select", {
    type: "enum",
    default: "jpg,png",
    choices: ["jpg", "png", "gif"],
    multiple: true,
  }),
  setting("workbench.hosts", "list", "text", { default: "nas.local", pattern: "[a-z0-9.-]+", multiple: true }),
  setting("workbench.rules", "code", "code", { default: "keep: 7\n", language: "yaml" }),
];
const entries = reactive<Record<string, Entry>>(
  Object.fromEntries(
    settings.map((one) => [one.key, { key: one.key, value: one.default, default: one.default, source: "default" }]),
  ),
);

function save(key: string, value: string): void {
  const entry = entries[key];
  if (entry !== undefined) {
    entries[key] = { ...entry, value, source: "system" };
  }
}

function inherit(key: string): void {
  const entry = entries[key];
  if (entry !== undefined) {
    entries[key] = { ...entry, value: entry.default, source: "default" };
  }
}
</script>

<template>
  <div class="vstack gap-3">
    <template v-for="one in settings" :key="one.key">
      <SettingField
        v-if="entries[one.key]"
        :setting="one"
        :entry="entries[one.key]!"
        scope="system"
        :busy="false"
        @save="save(one.key, $event)"
        @inherit="inherit(one.key)"
      />
    </template>
  </div>
</template>
