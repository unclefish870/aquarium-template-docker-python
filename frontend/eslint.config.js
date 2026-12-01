// ESLint checks the Vue components and the TypeScript (UI-09); Biome formats TypeScript and checks JS, CSS
// and JSON. The rules below hold the one way components are written: <script setup lang="ts">, no <style>
// (the styles are Sass partials in src/styles/, UI-06).
import { defineConfig } from "eslint/config";
import pluginRegexp from "eslint-plugin-regexp";
import pluginVue from "eslint-plugin-vue";
import pluginVueA11y from "eslint-plugin-vuejs-accessibility";
import tseslint from "typescript-eslint";

// The first segments of the program's own addresses (Django's urls.py). Below a reverse proxy's base path (SEC-07) a
// fixed address would miss the program: every one goes through address() of src/api/base.ts, which names them, or is
// the path of an API call, which api/http.ts puts below the base path.
const OWN = String.raw`\/(api|app(?:-icons)?|login|logout|logged-out|setup|health|icon|icon-alert|o|static|manifest|metrics|llms)([\/.?]|$)`;
const FIXED =
  "A fixed address of the program misses its base path behind a reverse proxy: use address() of src/api/base.ts.";
const PASSED =
  ":not(CallExpression[callee.name='address'] *):not(CallExpression[callee.property.name='call'] > *)";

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
      // No left-over of a debugging session: warnings and errors reach the console on purpose (src/app/errors.ts).
      "no-console": ["error", { allow: ["warn", "error"] }],
      "no-debugger": "error",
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
  {
    files: ["src/**/*.ts", "src/**/*.vue"],
    ignores: ["src/api/base.ts", "src/api/generated.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        { selector: `Literal[value=/^${OWN}/]${PASSED}`, message: FIXED },
        {
          selector: `TemplateLiteral${PASSED} > TemplateElement:first-child[value.raw=/^${OWN}/]`,
          message: FIXED,
        },
      ],
      "vue/no-restricted-static-attribute": [
        "error",
        { key: "/^(href|src|action)$/", value: "/^\\/(?!\\/)/", message: FIXED },
      ],
    },
  },
);
