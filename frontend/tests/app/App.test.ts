// The frame of the app (UI-05): session and texts first, the navigation by role, the title and language, the
// sign-out, the polled events.
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CSRF_COOKIE, type PolledEvents } from "../../src/api/generated";
import { onSignedOut } from "../../src/api/http";
import { signedOutAddress } from "../../src/app/session";
import { answers, EVENTS, MEMBER, server, TEXTS } from "../server";
import { mountApp, unmountAll } from "./mount";

// The frame's own views: a project's views and sidebar entries are its own (project-views.test.ts).
vi.mock("../../src/project/routes", () => ({ PROJECT_ROUTES: [], PROJECT_NAV: [] }));

afterEach(() => {
  unmountAll();
  vi.useRealTimers();
  onSignedOut(() => undefined);
});

describe("the app", () => {
  it("shows placeholders until the session and the texts are there", async () => {
    let answer = () => {};
    const texts = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get("/api/v1/texts", async () => {
        await texts;
        return HttpResponse.json(TEXTS);
      }),
    );
    const { wrapper } = await mountApp("/");
    expect(wrapper.find("[aria-busy=true] .placeholder").exists()).toBe(true);
    expect(wrapper.find("nav").exists()).toBe(false);
    answer(); // the call ends within its test (tests/setup.ts)
  });

  it("shows the user, the program and the administrator's navigation", async () => {
    const { wrapper } = await mountApp("/");
    expect(wrapper.find(".navbar-brand").text()).toBe("aquarium");
    expect(wrapper.text()).toContain("Signed in as ada");
    expect(wrapper.find("h1").text()).toBe("Status");
    expect(wrapper.text()).toContain("Version 1.2.3");
    const links = wrapper.findAll(".navbar-nav a").map((link) => link.text());
    // The last two are the user's menu; the workbench only in a build of the dev container, where the tests run.
    expect(links).toEqual([
      "Status",
      "Jobs",
      "Schedules",
      "Backups",
      "Settings",
      "Administration",
      ...(__WORKBENCH__ ? ["Workbench"] : []),
      "My profile",
      "About",
    ]);
  });

  it("folds the frame's views under System, unfolded while one of them is shown", async () => {
    const { wrapper, router } = await mountApp("/about");
    const system = wrapper.find(".navbar-nav button.app-nav-group");
    expect(system.text()).toBe("System");
    expect(system.attributes("aria-expanded")).toBe("false");
    await system.trigger("click");
    expect(system.attributes("aria-expanded")).toBe("true");
    await system.trigger("click");
    expect(system.attributes("aria-expanded")).toBe("false");
    await router.push({ name: "schedules" });
    await vi.waitFor(() => expect(system.attributes("aria-expanded")).toBe("true"));
    expect(wrapper.find(`#${system.attributes("aria-controls")}`).exists()).toBe(true);
  });

  it("names the tab after the view and the program, in the texts' language", async () => {
    server.use(answers.texts({ ...TEXTS, language: "de" }));
    await mountApp("/admin/events");
    expect(document.title).toBe("Events · aquarium");
    expect(document.documentElement.lang).toBe("de");
  });

  it("keeps administration views from other accounts", async () => {
    server.use(answers.session(MEMBER));
    const { wrapper, router } = await mountApp("/admin/events");
    expect(router.currentRoute.value.name).toBe("status");
    const links = wrapper.findAll(".navbar-nav a").map((link) => link.text());
    expect(links).toEqual([
      "Status",
      "Jobs",
      "Schedules",
      ...(__WORKBENCH__ ? ["Workbench"] : []),
      "My profile",
      "About",
    ]);
    expect(wrapper.text()).not.toContain("Events by level");
  });

  it("sends an unknown address to the status page", async () => {
    const { router } = await mountApp("/no/such/view");
    expect(router.currentRoute.value.name).toBe("status");
  });

  it("signs out with a form to the server, with the CSRF token it has when the form leaves", async () => {
    document.cookie = `${CSRF_COOKIE}=token`;
    const { wrapper } = await mountApp("/");
    const form = wrapper.find("form[action='/logout']");
    expect(form.attributes("method")).toBe("post");
    // Signing in again in another tab gives a new token.
    document.cookie = `${CSRF_COOKIE}=newer`;
    form.element.addEventListener("submit", (event) => event.preventDefault());
    await form.trigger("submit");
    expect(form.find("input[name=csrfmiddlewaretoken]").element).toHaveProperty("value", "newer");
    document.cookie = `${CSRF_COOKIE}=; max-age=0`;
  });

  it("says why the session ended, and the sign-in comes back afterward", async () => {
    const signedOut = vi.fn();
    onSignedOut(signedOut);
    const headers = { "X-Aquarium-Signed-Out": "password" };
    server.use(http.get("/api/v1/session", () => HttpResponse.json({}, { status: 401, headers })));
    await mountApp("/");
    expect(signedOut).toHaveBeenCalledWith("password");
    expect(
      signedOutAddress({ pathname: "/app/events", search: "?a=1", hash: "" }, "password"),
    ).toBe("/logged-out?reason=password&next=%2Fapp%2Fevents%3Fa%3D1");
  });

  it("shows a new event without a reload, asking only for what came after", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const asked: (string | null)[] = [];
    const newer: PolledEvents = {
      schema_version: 1,
      events: [
        {
          id: 4,
          at: "2026-10-23T10:03:00+00:00",
          level: "error",
          event: "job_failed",
          error_id: null,
          fields: {},
        },
      ],
      last: 4,
    };
    server.use(
      http.get("/api/v1/events", ({ request }) => {
        const after = new URL(request.url).searchParams.get("after");
        asked.push(after);
        return HttpResponse.json(after === null ? EVENTS : newer);
      }),
    );
    const { wrapper } = await mountApp("/admin/events");
    // MSW answers on timers of its own, which run on the fake clock too.
    for (let step = 0; step < 20 && wrapper.findAll("tbody tr").length === 0; step++) {
      await vi.advanceTimersByTimeAsync(10);
    }
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
    await vi.advanceTimersByTimeAsync(2_500);
    expect(asked.at(-1)).toBe("3");
    expect(wrapper.findAll("tbody tr")).toHaveLength(4);
    expect(wrapper.find("tbody tr code").text()).toBe("job_failed");
  });
});
