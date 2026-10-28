// Builds the Vue app into the web interface's static folder (UI-05, UI-10). The files keep fixed names until
// M6 C1 (hashed names and a manifest); the folder is never committed. Vitest runs the component tests with the same
// configuration.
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
  // Where Django serves the build; chunks the app loads later (the API page) are found from here.
  base: "/static/build/vue/",
  build: {
    outDir: "../src/app/entrypoints/web/static/build/vue",
    emptyOutDir: true,
    // Swagger UI is one package of 1.5 MB that only its page loads (block api-docs); every other chunk stays far
    // below this.
    chunkSizeWarningLimit: 1600,
    // Every asset a file of its own: the CSP refuses data: addresses (SEC-08).
    assetsInlineLimit: 0,
    // The polyfill would be an inline script, which the CSP forbids (SEC-08).
    modulePreload: { polyfill: false },
    rolldownOptions: {
      input: {
        app: "src/app/main.ts",
      },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name][extname]",
        // Vue and the other packages in one file of their own, shared by every entry. Swagger UI (block api-docs)
        // stays apart: only its page loads it.
        codeSplitting: {
          groups: [
            { name: "swagger", test: /node_modules\/swagger-ui-dist/, priority: 2 },
            { name: "vendor", test: /node_modules/, priority: 1 },
          ],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts"],
  },
});
