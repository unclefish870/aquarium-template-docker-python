// Mounts the app or one of its components as main.ts does: Pinia, Pinia Colada, BootstrapVueNext, the router with
// a history in memory; the API answers through MSW (tests/server.ts).
import { PiniaColada } from "@pinia/colada";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createBootstrap } from "bootstrap-vue-next";
import { createPinia, setActivePinia } from "pinia";
import { type Component, ref } from "vue";
import { createMemoryHistory } from "vue-router";
import App from "../../src/app/App.vue";
import { BASE, createAppRouter } from "../../src/app/router";
import { TEXTS as PROVIDED } from "../../src/app/session";
import { TEXTS } from "../server";

// Everything mounted, so that a test can end it: a mounted app keeps polling.
const mounted: Pick<VueWrapper, "unmount">[] = [];

/** Unmounts everything the tests mounted and empties the page. */
export function unmountAll(): void {
  for (const wrapper of mounted.splice(0)) {
    wrapper.unmount();
  }
  document.body.innerHTML = "";
}

function plugins() {
  const pinia = createPinia();
  setActivePinia(pinia);
  return [pinia, PiniaColada, createBootstrap({ orchestrator: false })];
}

/** The whole app at an address below /app/, once its first calls are answered. */
export async function mountApp(path = "/") {
  const installed = plugins();
  const router = createAppRouter(createMemoryHistory(BASE));
  const wrapper = mount(App, {
    global: { plugins: [...installed, router] },
    attachTo: document.body,
  });
  mounted.push(wrapper);
  await router.isReady();
  await router.push(path);
  await flushPromises();
  return { wrapper, router };
}

/** One component with the texts App.vue would provide. */
export async function mountPart<C extends Component>(
  component: C,
  props: Record<string, unknown> = {},
) {
  const wrapper = mount(component, {
    props: props as never,
    global: { plugins: plugins(), provide: { [PROVIDED as symbol]: ref(TEXTS) } },
    attachTo: document.body,
  });
  mounted.push(wrapper);
  await flushPromises();
  return wrapper;
}
