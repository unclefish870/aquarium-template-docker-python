// Mounts an island as islands/main.ts does: BootstrapVueNext, the texts, the start values Django gives; the API
// answers through MSW (tests/server.ts). Where an island sends the browser, `opened` records.
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createBootstrap } from "bootstrap-vue-next";
import { vi } from "vitest";
import { type Component, ref } from "vue";
import { browser } from "../../src/islands/browser";
import type { Start } from "../../src/islands/start";
import { TEXTS as PROVIDED } from "../../src/texts";
import { TEXTS } from "../server";

const mounted: VueWrapper[] = [];

/** The start values every island gets. */
export const START: Start = {
  language: "en",
  texts: TEXTS.texts,
  csrf_cookie: "aquarium_csrf",
  program: "aquarium",
};

export function unmountAll(): void {
  for (const wrapper of mounted.splice(0)) {
    wrapper.unmount();
  }
  document.body.innerHTML = "";
  vi.restoreAllMocks();
}

/** The island with its start values; `opened` collects the pages it opens. */
export async function mountIsland(island: Component, start: Record<string, unknown>) {
  const opened: string[] = [];
  vi.spyOn(browser, "open").mockImplementation((address) => {
    opened.push(address);
  });
  const wrapper = mount(island, {
    props: { start: { ...START, ...start } } as never,
    global: {
      plugins: [createBootstrap({ orchestrator: false })],
      provide: { [PROVIDED as symbol]: ref(TEXTS) },
    },
    attachTo: document.body,
  });
  mounted.push(wrapper);
  await flushPromises();
  return { wrapper, opened };
}

/** Types into a field and sends its form. */
export async function fill(wrapper: VueWrapper, values: Record<string, string>): Promise<void> {
  for (const [name, value] of Object.entries(values)) {
    await wrapper.find(`input[id$="-${name}"]`).setValue(value);
  }
}

export async function send(wrapper: VueWrapper, button: string): Promise<void> {
  const found = wrapper.findAll("button").find((one) => one.text().includes(button));
  if (found === undefined) {
    throw new Error(`no button "${button}"`);
  }
  await found.element.closest("form")?.dispatchEvent(new Event("submit"));
  await flushPromises();
}

/** An error answer of the API, with its headers. */
export function refusal(
  status: number,
  message: string,
  argument: string | null = null,
  headers = {},
) {
  return {
    body: { schema_version: 1, error: { message, exit_code: 2, error_id: null, argument } },
    init: { status, headers },
  };
}
