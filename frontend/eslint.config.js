// ESLint checks the Vue components and the TypeScript (UI-09); Biome formats TypeScript and checks JS, CSS
// and JSON. The rules below hold the one way components are written: <script setup lang="ts">, no <style>
// (the styles are Sass partials in src/styles/, UI-06).
import { defineConfig } from "eslint/config";
import pluginRegexp from "eslint-plugin-regexp";
import pluginVue from "eslint-plugin-vue";
import pluginVueA11y from "eslint-plugin-vuejs-accessibility";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["node_modules/", ".stryker-tmp/", "reports/"] },
  tseslint.configs.strict,
  pluginVue.configs["flat/recommended"],
  pluginVueA11y.configs["flat/recommended"],
  pluginRegexp.configs["flat/recommended"],
  {
    files: ["**/*.vue"],
    languageOptions: { parserOptions: { parser: tseslint.parser } },
  },
  {
    // Dropping a file is the pointer's way into the upload zone; the keyboard opens the file dialog with its button.
    files: ["src/transfer/UploadZone.vue"],
    rules: { "vuejs-accessibility/no-static-element-interactions": "off" },
  },
  {
    rules: {
      "vue/block-lang": ["error", { script: { lang: "ts" } }],
      "vue/component-api-style": ["error", ["script-setup"]],
      "vue/max-attributes-per-line": ["error", { singleline: { max: 3 } }],
      // A dialog the user opened may put the focus into its field; a plain element never takes it on load.
      "vuejs-accessibility/no-autofocus": ["error", { ignoreNonDOM: true }],
      // The label names its field with `for`; the fields are components, which the rule cannot follow into.
      "vuejs-accessibility/label-has-for": ["error", { required: { some: ["nesting", "id"] } }],
      "vue/no-restricted-block": [
        "error",
        { element: "style", message: "Styles go into a Sass partial in src/styles/." },
      ],
    },
  },
);
