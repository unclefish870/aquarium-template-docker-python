// The administration page "API" (block api-docs, UI-18): only for administrators, Swagger UI read-only in
// operation and with "Try it out" in development mode.
import { afterEach, describe, expect, it } from "vitest";
import { swaggerOptions } from "../../src/api-docs/swagger";
import { mountApp, unmountAll } from "../app/mount";
import { answers, MEMBER, server } from "../server";

afterEach(() => {
  document.cookie = "aquarium_csrf=; max-age=0";
  unmountAll();
});

describe("the API page", () => {
  it("is linked for administrators", async () => {
    const { wrapper } = await mountApp("/");
    expect(wrapper.findAll(".navbar-nav a").map((link) => link.text())).toContain("API");
  });

  it("is neither linked nor open for other accounts", async () => {
    server.use(answers.session(MEMBER));
    const { wrapper, router } = await mountApp("/admin/api");
    expect(router.currentRoute.value.name).toBe("overview");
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
    document.cookie = "aquarium_csrf=token";
    const options = swaggerOptions(element, {}, true);
    expect(options.supportedSubmitMethods).toEqual(["get", "post", "delete"]);
    const request = options.requestInterceptor({ headers: {} });
    expect(request.headers["X-CSRFToken"]).toBe("token");
  });
});
