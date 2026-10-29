// The Vue app (UI-05) on the page index.html: Pinia for interface state, Pinia Colada for server state (UI-08),
// BootstrapVueNext's registries for its components (UI-07), the router. When the session ends, every view goes to
// the sign-in, which brings the browser back to the same address afterwards. With the block installable-app the
// service worker comes after the app.
import { PiniaColada } from "@pinia/colada";
import { createBootstrap } from "bootstrap-vue-next";
import { createPinia } from "pinia";
import { createApp } from "vue";
import { onSignedOut } from "../api/http";
import { registerServiceWorker } from "../installable-app/service-worker"; // aquarium:block installable-app
import App from "./App.vue";
import { createAppRouter } from "./router";
import { signInAddress } from "./session";

onSignedOut(() => window.location.assign(signInAddress(window.location)));

createApp(App)
  .use(createPinia())
  .use(PiniaColada)
  .use(createBootstrap({ orchestrator: false }))
  .use(createAppRouter())
  .mount("#app");
registerServiceWorker(); // aquarium:block installable-app
