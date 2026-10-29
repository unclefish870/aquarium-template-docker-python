// ESLint checks the Vue components and the TypeScript (UI-09); Biome formats TypeScript and checks JS, CSS
// and JSON. The rules below hold the one way components are written: <script setup lang="ts">, no <style>
// (the styles are Sass partials in src/styles/, UI-06).
import { defineConfig } from "eslint/config";
import pluginVue from "eslint-plugin-vue";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["node_modules/"] },
  tseslint.configs.strict,
  pluginVue.configs["flat/recommended"],
  {
    files: ["**/*.vue"],
    languageOptions: { parserOptions: { parser: tseslint.parser } },
  },
  {
    rules: {
      "vue/block-lang": ["error", { script: { lang: "ts" } }],
      "vue/component-api-style": ["error", ["script-setup"]],
      "vue/max-attributes-per-line": ["error", { singleline: { max: 3 } }],
      "vue/no-restricted-block": [
        "error",
        { element: "style", message: "Styles go into a Sass partial in src/styles/." },
      ],
    },
  },
);
