// The administration page "API" (block external-access, UI-18): only for administrators, Swagger UI read-only in
// operation and with "Try it out" in development mode.
import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { CSRF_COOKIE } from "../../src/api/generated";
import { fitIntoThePage, swaggerOptions } from "../../src/api-docs/swagger";
import { mountApp, unmountAll } from "../app/mount";
import { answers, MEMBER, server } from "../server";

afterEach(() => {
  document.cookie = `${CSRF_COOKIE}=; max-age=0`;
  unmountAll();
});

describe("the API page", () => {
  it("is a tile of the administration, and leads back there", async () => {
    const { wrapper, router } = await mountApp("/admin");
    const tile = wrapper.findAll("a.card").find((link) => link.text().startsWith("API reference"));
    expect(tile?.attributes("href")).toBe("/app/admin/api");
    await router.push({ name: "api" });
    await flushPromises();
    expect(wrapper.find(".page-header a").attributes("href")).toBe("/app/admin");
  });

  it("is neither linked nor open for other accounts", async () => {
    server.use(answers.session(MEMBER));
    const { wrapper, router } = await mountApp("/admin/api");
    expect(router.currentRoute.value.name).toBe("status");
    expect(wrapper.findAll(".navbar-nav a").map((link) => link.text())).not.toContain("API");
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
    document.cookie = `${CSRF_COOKIE}=token`;
    const options = swaggerOptions(element, {}, true);
    expect(options.supportedSubmitMethods).toEqual(["get", "post", "delete"]);
    const request = options.requestInterceptor({ headers: {} });
    expect(request.headers["X-CSRFToken"]).toBe("token");
  });

  it("authorizes with a bearer token or client credentials, never with MCP's authorization code", () => {
    const spec = {
      openapi: "3.1.0",
      components: {
        schemas: { A: {} },
        securitySchemes: {
          bearer: { type: "http", scheme: "bearer" },
          oauth2: {
            type: "oauth2",
            flows: { clientCredentials: { tokenUrl: "/o/token/", scopes: {} } },
          },
          mcp: {
            type: "oauth2",
            flows: { authorizationCode: { authorizationUrl: "/o/authorize/", scopes: {} } },
          },
        },
      },
    };
    const shown = swaggerOptions(element, spec, false).spec as typeof spec;
    expect(Object.keys(shown.components.securitySchemes)).toEqual(["bearer", "oauth2"]);
    expect(shown.components.schemas).toEqual({ A: {} });
    expect(Object.keys(spec.components.securitySchemes)).toEqual(["bearer", "oauth2", "mcp"]); // unchanged
    expect(swaggerOptions(element, {}, false).spec).toEqual({});
  });
});

describe("Swagger UI in the app's page", () => {
  it("has a heading of the second level, also when it draws again", async () => {
    const element = document.createElement("div");
    element.innerHTML = '<h1 class="title">app 1.0.0</h1><main id="operations"></main>';
    const watcher = fitIntoThePage(element);
    expect(element.querySelector("h1")?.getAttribute("aria-level")).toBe("2");
    element.querySelector("h1")?.replaceWith(document.createElement("h1"));
    await Promise.resolve();
    expect(element.querySelector("h1")?.getAttribute("aria-level")).toBe("2");
    watcher.disconnect();
    element.append(document.createElement("h1"));
    await Promise.resolve();
    expect(element.querySelectorAll("h1")[1]?.hasAttribute("aria-level")).toBe(false);
    expect(element.querySelector("main")?.hasAttribute("role")).toBe(false);
  });
});
