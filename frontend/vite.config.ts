// Builds the Vue islands (and the app) into the web interface's static folder (UI-09, UI-10). The files keep
// fixed names, so the pages link them without a manifest; the folder is never committed. Vitest runs the
// component tests with the same configuration.
import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [vue()],
  define: {
    // Composition API only (UI-09), no devtools hooks in the build.
    __VUE_OPTIONS_API__: "false",
    __VUE_PROD_DEVTOOLS__: "false",
    __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: "false",
  },
  build: {
    outDir: "../src/app/entrypoints/web/static/build/vue",
    emptyOutDir: true,
    // The polyfill would be an inline script, which the CSP forbids (SEC-08).
    modulePreload: { polyfill: false },
    rolldownOptions: {
      input: {
        islands: "src/islands.ts",
        app: "src/app/main.ts", // aquarium:block vue-app
      },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name][extname]",
        // Vue and the other packages in one file of their own, shared by every entry.
        codeSplitting: { groups: [{ name: "vendor", test: /node_modules/ }] },
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts"],
  },
});
