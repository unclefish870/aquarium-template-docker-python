// The administration page "API" (block api-docs, UI-18): only for administrators, Swagger UI read-only in
// operation and with "Try it out" in development mode.
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory } from "vue-router";
import { swaggerOptions } from "../../src/api-docs/swagger";
import App from "../../src/app/App.vue";
import { createAppRouter } from "../../src/app/router";
import { answerWith, EVENTS, TEXTS } from "../fixtures";

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "aquarium_csrf=; max-age=0";
});

async function app(admin: boolean) {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createAppRouter("/app/", admin, createMemoryHistory("/app/"));
  await router.push("/admin/api");
  const wrapper = mount(App, {
    props: { base: "/app/", source: "/api/v1/events", texts: TEXTS, admin, development: false },
    global: { plugins: [pinia, router], stubs: { ApiView: true } },
  });
  await flushPromises();
  return { wrapper, router };
}

describe("the API page", () => {
  it("is linked and open for administrators", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { wrapper, router } = await app(true);
    expect(router.currentRoute.value.name).toBe("api");
    expect(wrapper.findAll("nav a").map((link) => link.text())).toContain("vue.api.nav");
  });

  it("is neither linked nor open for other accounts", async () => {
    vi.stubGlobal("fetch", answerWith(EVENTS));
    const { wrapper, router } = await app(false);
    expect(router.currentRoute.value.name).toBe("overview");
    expect(wrapper.findAll("nav a")).toHaveLength(2);
  });
});

describe("Swagger UI", () => {
  const element = document.createElement("div");

  it("is read-only in operation and asks no server on the internet", () => {
    const options = swaggerOptions(element, {}, false);
    expect(options.supportedSubmitMethods).toEqual([]);
    expect(options.validatorUrl).toBeNull();
    expect(options.deepLinking).toBe(false);
  });

  it("tries calls in development mode, with the CSRF token", () => {
    document.cookie = "aquarium_csrf=token";
    const options = swaggerOptions(element, {}, true);
    expect(options.supportedSubmitMethods).toEqual(["get", "post", "delete"]);
    const request = options.requestInterceptor({ headers: {} });
    expect(request.headers["X-CSRFToken"]).toBe("token");
  });
});
