// Builds the Vue app, the islands, the stylesheet and icons.svg into the web interface's static folder (UI-06, UI-10): every file
// with a content hash in its name, listed in .vite/manifest.json, from which Django links them, and the app's page
// index.html, which Django serves for every address below /app/. The folder is never committed. `vite` alone is the
// dev server of scripts/vue.py dev. Vitest runs the tests with the same configuration. The build names no path of the
// host: below a reverse proxy's base path the same build serves (build/base-path.ts, SEC-07).
import { resolve } from "node:path";
import vue from "@vitejs/plugin-vue";
import { visualizer } from "rollup-plugin-visualizer";
import type { Plugin } from "vite";
import checker from "vite-plugin-checker";
import vueDevTools from "vite-plugin-vue-devtools";
import { defineConfig } from "vitest/config";
import { basePlaceholder, builtUrls } from "./build/base-path.ts";
import { dataUrlsToFiles } from "./build/data-urls.ts";
import { iconSprite } from "./build/icons.ts";
import { installableApp } from "./build/installable-app.ts"; // aquarium:block installable-app
import { cssProperties, sassOptions } from "./build/styles.ts";

const ROOT = resolve(import.meta.dirname, "..");
const UI_JSON = resolve(ROOT, "config/frontend/ui.json");
// Where Django serves the build, and where the dev server serves the sources; the build itself has a relative base.
const SERVED = "static/build/vue/";
const BASE = `/${SERVED}`;
// Django in the dev container: serve on the container's port (CTR-10), started by scripts/vue.py dev.
const DJANGO = process.env.AQUARIUM_DEV_TARGET ?? "http://127.0.0.1:8080";
// Tells Django that a page goes through the dev server; only in development mode it then links the dev server's
// sources and loosens the CSP for them (web/assets.py, DEV_SERVER_HEADER).
const DEV_SERVER_HEADER = "X-Aquarium-Dev-Server";
// The app's addresses, as Django's urls.py has them.
const APP = "/app/";
// The workbench (UI-12) with its development packages, Faker and Color.js, only in a build in the dev container,
// which sets this variable (compose.dev.yaml). The image's stage `frontend` never does: its app has no workbench, so
// no development package reaches a shipped program (SEC-13), and forgetting the variable leaves it out, too.
const WORKBENCH = process.env.AQUARIUM_DEV_CONTAINER === "1";
// The largest chunk the build accepts without a warning, in kB; tests/integration/test_vue_bundles.py keeps the
// limits of each file by its name.
const CHUNK_WARNING_KB = Math.max(
  1000, // the dictionaries of the password strength, loaded on use
  1600, // aquarium:block external-access
);
// Where scripts/vue.py treemap wants the picture of the build: which package takes how much of which file.
const TREEMAP = process.env.AQUARIUM_TREEMAP;

/** On the dev server, every address of the app gets the app's page with hot reload, as Django serves the built one. */
function appPage(): Plugin {
  return {
    name: "aquarium-app-page",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((request, _response, next) => {
        if (request.url?.startsWith(APP)) {
          request.url = `${BASE}index.html`;
        }
        next();
      });
    },
  };
}

export default defineConfig(({ command }) => ({
  plugins: [
    vue(),
    // Only on the dev server (not in Vitest), into the app's entry, so that the Django pages do not get it.
    process.env.VITEST ? [] : vueDevTools({ appendTo: "src/app/main.ts" }),
    // On the dev server, vue-tsc and ESLint check in the background and show what they find in the terminal and
    // over the page (UI-09); the gates run both for the build.
    process.env.VITEST
      ? []
      : checker({
          vueTsc: true,
          eslint: { lintCommand: "eslint --max-warnings 0 .", useFlatConfig: true },
          enableBuild: false,
        }),
    appPage(),
    iconSprite(resolve(ROOT, "src/app/entrypoints/web/templates")),
    dataUrlsToFiles(),
    basePlaceholder(),
    // aquarium:begin block installable-app
    // The service worker lies at /app/sw.js and finds the build relative to itself.
    installableApp(`..${BASE}`, APP, UI_JSON),
    // aquarium:end block installable-app
    TREEMAP
      ? visualizer({ filename: TREEMAP, template: "treemap", gzipSize: true, brotliSize: true })
      : [],
  ],
  define: {
    // Composition API only (UI-09), no devtools hooks in the build.
    __VUE_OPTIONS_API__: "false",
    __VUE_PROD_DEVTOOLS__: "false",
    __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: "false",
    __WORKBENCH__: JSON.stringify(WORKBENCH),
  },
  base: command === "build" ? "./" : BASE,
  experimental: { renderBuiltUrl: builtUrls(SERVED) },
  css: {
    preprocessorOptions: {
      scss: sassOptions(UI_JSON, import.meta.dirname),
    },
    // One prefix for the custom properties and the dark mode of the device, for every stylesheet (build/styles.ts).
    postcss: { plugins: [cssProperties(UI_JSON)] },
  },
  server: {
    // All addresses in the container; scripts/dev publishes the port on the host's 127.0.0.1 only (UI-10).
    host: "0.0.0.0",
    port: Number(process.env.AQUARIUM_DEV_PORT ?? 5173),
    strictPort: true,
    // The frontend, and the i18n files, whose `offline` texts the app takes along (src/app/connection.ts).
    fs: { allow: [import.meta.dirname, resolve(ROOT, "config/frontend/i18n")] },
    // Everything but the dev server's own files and the app's page goes to Django: pages, API, login, htmx, so that
    // cookie, CSRF and addresses are those of production, on one origin. A signed-out browser gets the app's page
    // too; its first call answers 401, and the app goes to the login (UI-05).
    proxy: {
      [`^/(?!${BASE.slice(1)}|${APP.slice(1)})`]: {
        target: DJANGO,
        headers: { [DEV_SERVER_HEADER]: "1" },
      },
    },
  },
  build: {
    outDir: "../src/app/entrypoints/web/static/build/vue",
    emptyOutDir: true,
    manifest: true,
    chunkSizeWarningLimit: CHUNK_WARNING_KB,
    // Every asset a file of its own: the CSP refuses data: addresses (SEC-08).
    assetsInlineLimit: 0,
    // The polyfill would be an inline script, which the CSP forbids (SEC-08).
    modulePreload: { polyfill: false },
    // The stylesheet for browsers with light-dark() (all since 2024): Lightning CSS would otherwise replace Tabler's
    // light-dark() with custom properties set once on :root, and a part of the page with a colour mode of its own,
    // such as a dark pane of the workbench in a light page, would keep the page's colours for its fields and surfaces.
    cssTarget: ["chrome123", "edge123", "firefox120", "safari17.5"],
    rolldownOptions: {
      input: {
        app: "index.html",
        pages: "src/pages/main.ts",
        islands: "src/islands/main.ts",
        site: "src/styles/site.scss",
      },
      output: {
        entryFileNames: "[name]-[hash].js",
        chunkFileNames: "[name]-[hash].js",
        assetFileNames: "[name]-[hash][extname]",
        // Vue and the other packages in one file of their own, shared by every entry. ECharts and CodeMirror stay apart,
        // as the large packages of blocks do: only their pages load them. So does the workbench with its development
        // packages, which the service worker leaves out.
        codeSplitting: {
          groups: [
            // The workbench's development packages, which have no dependencies of their own: a group captures a
            // module's dependencies too, and would take shared ones away from the app. The workbench's own files
            // need no group; its view is loaded on use and gets a chunk of its own.
            { name: "workbench-faker", test: /node_modules\/@faker-js\//, priority: 3 },
            { name: "workbench", test: /node_modules\/colorjs\.io\//, priority: 3 },
            {
              name: "editor",
              test: /node_modules\/(@codemirror|@lezer|style-mod|crelt|w3c-keyname|@marijn)\//,
              priority: 2,
            },
            // aquarium:begin block external-access
            // Swagger UI, one package of 1.5 MB that only its page loads
            { name: "swagger", test: /node_modules\/swagger-ui-dist/, priority: 2 },
            // aquarium:end block external-access
            // ECharts and its renderer, which bring their helper tslib along. Not vue-echarts: the group would capture
            // its dependency Vue, and every entry would load ECharts with it.
            { name: "charts", test: /node_modules\/(echarts|zrender)\//, priority: 2 },
            // Split by the entries that load them, so that the islands load no package only the app needs.
            { name: "vendor", test: /node_modules/, priority: 1, entriesAware: true },
          ],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts"],
    setupFiles: ["tests/setup.ts", "tests/charts/setup.ts"],
    // Coverage of the sources (QUA-10), with `npm test`: the generated client and the entries, which only start
    // the app, are left out; the browser tests cover those.
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,vue}"],
      exclude: ["src/api/generated.ts", "src/**/*.d.ts", "src/**/main.ts"],
      reporter: ["text-summary", "html"],
      reportsDirectory: "reports/coverage",
      thresholds: { lines: 90, statements: 90, functions: 85, branches: 75 },
    },
  },
}));
