<script setup lang="ts">
// One setting as the settings page shows it (UI-08): label, key and help from the definition, the field its widget
// names, where the value in effect comes from, and whether a change needs a restart. Saving and going back to the
// inherited value are the page's; the field checks the value as the definition says first, and shows the server's
// refusal. The widget `code` is the code editor in the setting's language, loaded on first use; the server's refusal
// marks its text. A value an environment variable fixes cannot be changed here. A number shows its unit and steps; a
// list of choices shows one box per choice, a list of texts one entry per line, and both go to the server separated
// by commas. A setting that applies only when another has a value says so, and stays inactive otherwise.
import {
  BButton,
  BFormCheckbox,
  BFormCheckboxGroup,
  BFormInput,
  BFormSelect,
  BFormTextarea,
  BInputGroup,
} from "bootstrap-vue-next";
import { computed, defineAsyncComponent, ref, useId, watch } from "vue";
import { useTexts } from "../texts";
import { type Entry, entriesOf, fixed, invalid, type Scope, type Setting, storedHere } from "../app/settings";

const CodeEditor = defineAsyncComponent(() => import("./CodeEditor.vue"));

const props = defineProps<{
  setting: Setting;
  entry: Entry;
  scope: Scope;
  busy: boolean;
  /** The server's refusal of the last value this field saved. */
  refused?: string | null;
  /** The setting does not apply now: the setting its condition names has another value. */
  inactive?: boolean;
}>();
const emit = defineEmits<{ save: [value: string]; inherit: [] }>();

const { t } = useTexts();
const id = useId();
// A list of texts is edited one entry per line; every other value as the server writes it.
const lines = computed(() => props.setting.multiple && props.setting.type === "string");
// A list of choices is one box per choice, each with its own label; the setting's label names the group.
const boxes = computed(() => props.setting.multiple && props.setting.type === "enum");
const toDraft = (value: string) => (lines.value ? entriesOf(value).join("\n") : value);
const fromDraft = (text: string) =>
  lines.value
    ? text
        .split("\n")
        .map((line) => line.trim())
        .filter((line) => line !== "")
        .join(",")
    : text;
const draft = ref(toDraft(props.entry.value));
const problem = ref<string | null>(null);
const locked = computed(() => fixed(props.entry));
const disabled = computed(() => locked.value || props.busy || props.inactive === true);
// The boxes of a list of choices; the value keeps the order of the choices, as the server does.
const ticked = computed({
  get: () => entriesOf(draft.value),
  set: (chosen: string[]) => {
    draft.value = props.setting.choices.filter((choice) => chosen.includes(choice)).join(",");
  },
});
const step = computed(() =>
  props.setting.type === "float" ? (props.setting.step ?? "any") : undefined,
);
const shown = computed(() => problem.value ?? props.refused ?? null);
// In the code editor the problem marks the whole text.
const problems = computed(() =>
  shown.value === null ? [] : [{ from: 0, to: draft.value.length, message: shown.value }],
);
const changed = computed(() => fromDraft(draft.value) !== props.entry.value);
const choices = computed(() => props.setting.choices.map((choice) => ({ value: choice, text: choice })));
// The source and the default, as `set` says them in a terminal.
const origin = computed(() =>
  props.entry.source === "default"
    ? t("vue.settings.default", { value: props.entry.default })
    : t(`settings.source.${props.entry.source}`, { default: props.entry.default }),
);

// A value saved elsewhere, or by this field, becomes the field's value; an unsaved change stays.
watch(
  () => props.entry.value,
  (value, before) => {
    if (fromDraft(draft.value) === before) {
      draft.value = toDraft(value);
    }
  },
);

function save(): void {
  const value = fromDraft(draft.value);
  problem.value = invalid(props.setting, value, t);
  if (problem.value === null) {
    emit("save", value);
  }
}
</script>

<template>
  <form class="setting-field" novalidate @submit.prevent="save">
    <div class="d-flex flex-wrap align-items-baseline gap-2 mb-1">
      <label
        :id="`${id}-label`"
        class="form-label mb-0"
        :for="setting.widget === 'code' || boxes ? undefined : `${id}-value`"
      >{{ t(setting.label) }}</label>
      <code class="small">{{ setting.key }}</code>
    </div>
    <BFormCheckbox
      v-if="setting.widget === 'switch'"
      :id="`${id}-value`"
      :model-value="draft === 'true'"
      switch
      :disabled="disabled"
      :aria-describedby="`${id}-about`"
      @update:model-value="draft = $event ? 'true' : 'false'"
    >
      {{ draft === "true" ? t("vue.settings.on") : t("vue.settings.off") }}
    </BFormCheckbox>
    <CodeEditor
      v-else-if="setting.widget === 'code' && setting.language !== null"
      v-model="draft"
      :language="setting.language"
      :readonly="disabled"
      :labelledby="`${id}-label`"
      :problems="problems"
      :state="shown === null ? null : false"
    />
    <BFormCheckboxGroup
      v-else-if="boxes"
      :id="`${id}-value`"
      v-model="ticked"
      :options="choices"
      :disabled="disabled"
      :aria-labelledby="`${id}-label`"
      :aria-describedby="`${id}-about`"
    />
    <BFormSelect
      v-else-if="setting.widget === 'select'"
      :id="`${id}-value`"
      v-model="draft"
      :options="choices"
      :disabled="disabled"
      :aria-describedby="`${id}-about`"
    />
    <BFormTextarea
      v-else-if="lines"
      :id="`${id}-value`"
      v-model="draft"
      rows="3"
      :state="shown === null ? null : false"
      :disabled="disabled"
      :aria-describedby="`${id}-about`"
    />
    <BInputGroup v-else :append="setting.unit === null ? undefined : t(setting.unit)">
      <BFormInput
        :id="`${id}-value`"
        v-model="draft"
        :type="setting.widget === 'number' ? 'number' : 'text'"
        :min="setting.minimum ?? undefined"
        :max="setting.maximum ?? undefined"
        :step="step"
        :state="shown === null ? null : false"
        :disabled="disabled"
        :aria-describedby="`${id}-about`"
      />
    </BInputGroup>
    <p v-if="shown !== null" class="invalid-feedback d-block mb-0">
      {{ shown }}
    </p>
    <div :id="`${id}-about`" class="form-text">
      <p class="mb-1">
        {{ t(setting.help) }}
        <template v-if="lines">
          {{ t("vue.settings.one_per_line") }}
        </template>
      </p>
      <p v-if="inactive && setting.enabled_when !== null" class="mb-1">
        {{ t("vue.settings.inactive", { key: setting.enabled_when.key, value: setting.enabled_when.value }) }}
      </p>
      <p class="mb-0">
        {{ origin }}
        <template v-if="locked && setting.environment !== null">
          {{ t("vue.settings.fixed", { name: setting.environment }) }}
        </template>
        <template v-else-if="setting.restart">
          {{ t("vue.settings.restart") }}
        </template>
      </p>
    </div>
    <div v-if="!locked && !inactive" class="btn-list mt-2">
      <BButton
        type="submit"
        size="sm"
        variant="primary"
        :disabled="!changed || busy"
      >
        {{ t("vue.settings.save") }}
      </BButton>
      <BButton
        v-if="storedHere(entry, scope)"
        size="sm"
        variant="outline-secondary"
        :disabled="busy"
        @click="emit('inherit')"
      >
        {{ t(scope === "system" ? "vue.settings.to_default" : "vue.settings.to_inherited") }}
      </BButton>
    </div>
  </form>
</template>
