<script setup lang="ts">
// A choice from many (STK-02): BootstrapVueNext's autocomplete, a field that narrows the options while one types,
// with Fuse.js as in the command palette, so that a slip of the finger still finds the option. One value, or several
// as chips (Tabler's tags), each with a button that removes it; Backspace in the empty field marks the last chip and
// removes it on the second press. Keyboard and screen readers follow the combobox pattern of the WAI-ARIA APG, the
// texts are the program's (UI-15). A single choice has no button that empties it: a field that may stay empty offers
// an option for that, such as "inherited".
import { ChevronDown } from "@lucide/vue";
import { BAutocomplete, type SelectOption } from "bootstrap-vue-next";
import Fuse from "fuse.js";
import { useTexts } from "../texts";

export interface ComboOption {
  value: string;
  text: string;
  disabled?: boolean;
}

const model = defineModel<string | string[] | undefined>();

// Without a default, Vue would read a missing `state` as false, invalid.
withDefaults(
  defineProps<{
    options: readonly ComboOption[];
    /** The field's id, for its <label>. */
    id?: string;
    multiple?: boolean;
    placeholder?: string;
    disabled?: boolean;
    required?: boolean;
    /** The result of the form's check: `false` marks the field invalid, `null` leaves it unchecked. */
    state?: boolean | null;
  }>(),
  { id: undefined, placeholder: undefined, state: null },
);

const { t } = useTexts();

function narrowed(options: SelectOption[], words: string): SelectOption[] {
  if (words.trim() === "") {
    return options;
  }
  const fuse = new Fuse(options, { keys: ["text"], threshold: 0.4, ignoreLocation: true });
  return fuse.search(words).map((found) => found.item);
}
</script>

<template>
  <BAutocomplete
    :id="id"
    v-model="model"
    :options="options"
    :filter-function="narrowed"
    :multiple="multiple"
    :tags="multiple"
    :placeholder="placeholder"
    :disabled="disabled"
    :required="required"
    :state="state"
    no-clear-button
  >
    <template #toggle>
      <button
        type="button"
        class="btn btn-icon"
        :aria-label="t('vue.combobox.show')"
        :disabled="disabled"
      >
        <ChevronDown class="icon" aria-hidden="true" />
      </button>
    </template>
    <template #empty>
      {{ t("vue.combobox.none") }}
    </template>
    <template #tags="{ selected, remove, pendingDelete }">
      <span
        v-for="(option, index) in selected"
        :key="String(option.value)"
        class="tag"
        :class="{ 'b-autocomplete-tag-pending-delete': pendingDelete && index === selected.length - 1 }"
      >
        {{ option.text }}
        <button
          type="button"
          class="btn-close"
          :aria-label="t('vue.combobox.remove', { option: option.text ?? '' })"
          :disabled="disabled"
          @click="remove(option)"
        />
      </span>
    </template>
  </BAutocomplete>
</template>
