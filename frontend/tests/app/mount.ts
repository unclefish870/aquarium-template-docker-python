// Mounts the app or one of its components as main.ts does: Pinia, Pinia Colada, BootstrapVueNext, the router with
// a history in memory; the API answers through MSW (tests/server.ts).
import { PiniaColada } from "@pinia/colada";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createBootstrap } from "bootstrap-vue-next";
import { createPinia, setActivePinia } from "pinia";
import { vi } from "vitest";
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

/**
 * The element under `selector` (with the text `text`, if named) once it is on the page and stays. Modals, the side
 * panel, dropdowns and toasts appear after animation frames, which jsdom runs on timers of its own, and a modal draws
 * its content again once it takes its place in the stack: a fixed number of flushPromises() may come too early, or
 * find an element that is replaced a moment later. The element counts once two looks a poll apart find the same one;
 * timers run in the order they are due, so the frames asked for before the first look have run by the second. Fails,
 * naming what is missing, if it never comes.
 */
export async function shown<E extends Element = HTMLElement>(
  selector: string,
  text?: string,
): Promise<E> {
  const named = `${selector}${text === undefined ? "" : ` with the text "${text}"`}`;
  let seen: E | undefined;
  return vi.waitFor(() => {
    const found = [...document.querySelectorAll<E>(selector)].find(
      (element) => text === undefined || element.textContent?.trim() === text,
    );
    if (found === undefined) {
      throw new Error(`nothing on the page under ${named}`);
    }
    if (found !== seen) {
      seen = found;
      throw new Error(`${named} is still being drawn`);
    }
    return found;
  });
}

/** The button under `selector` with the label `label` once it is shown and can be pressed. */
export function enabled(selector: string, label: string): Promise<HTMLButtonElement> {
  return shown<HTMLButtonElement>(`${selector}:not(:disabled)`, label);
}

/** Types `value` into a field outside the mounted wrapper (a modal's), as the user would. */
export function typeInto(field: HTMLInputElement, value: string): void {
  field.value = value;
  field.dispatchEvent(new Event("input"));
}

/**
 * Types `value` into the field under `selector` once it is shown, and again if the modal drew its content once more at
 * that moment: what was typed into the field that went is lost.
 */
export async function fill(selector: string, value: string): Promise<void> {
  await vi.waitFor(
    async () => {
      typeInto(await shown<HTMLInputElement>(selector), value);
      if ((await shown<HTMLInputElement>(selector)).value !== value) {
        throw new Error(`the field under ${selector} was drawn again while the test typed`);
      }
    },
    { timeout: 5000 },
  );
}

/** One component with the texts App.vue would provide; with the app's router for a link to a view. */
export async function mountPart<C extends Component>(
  component: C,
  props: Record<string, unknown> = {},
  { slots, router }: { slots?: Record<string, string>; router?: boolean } = {},
) {
  const installed = router ? [createAppRouter(createMemoryHistory(BASE))] : [];
  const wrapper = mount(component, {
    props: props as never,
    slots,
    global: {
      plugins: [...plugins(), ...installed],
      provide: { [PROVIDED as symbol]: ref(TEXTS) },
    },
    attachTo: document.body,
  });
  mounted.push(wrapper);
  await flushPromises();
  return wrapper;
}
