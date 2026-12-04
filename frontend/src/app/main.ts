// The Vue app (UI-05) on the page index.html: Pinia for interface state, Pinia Colada for server state (UI-08),
// BootstrapVueNext's registries for its components (UI-07), the router. When the session ends, every view goes to
// the page that says why; its sign-in brings the browser back to the same address afterward. The app measures its Core Web Vitals
// for the server (vitals.ts) and reports the errors no view caught to its log (errors.ts). With the block
// installable-app the service worker comes after the app.
import { PiniaColada } from "@pinia/colada";
import { createBootstrap } from "bootstrap-vue-next";
import { createPinia } from "pinia";
import { createApp } from "vue";
import { onSignedOut } from "../api/http";
import { registerServiceWorker } from "../installable-app/service-worker"; // aquarium:block installable-app
import App from "./App.vue";
import { startErrorReports } from "./errors";
import { createAppRouter } from "./router";
import { signedOutAddress } from "./session";
import { startVitals } from "./vitals";

onSignedOut((reason) => window.location.assign(signedOutAddress(window.location, reason)));

const router = createAppRouter();
const app = createApp(App)
  .use(createPinia())
  .use(PiniaColada)
  .use(createBootstrap({ orchestrator: false }))
  .use(router);
startErrorReports(app);
app.mount("#app");
startVitals();
// aquarium:begin block installable-app
// Only in a build: the dev server serves no service worker, its files change with every save (UI-10).
if (import.meta.env.PROD) {
  registerServiceWorker(router);
}
// aquarium:end block installable-app
