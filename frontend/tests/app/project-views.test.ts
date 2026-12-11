// The views of the program's own modules (project/routes.ts, QUA-14): routed like the frame's, and in the sidebar
// above "System" or as a tile of the administration only for an account whose role opens them (UI-04, UI-05).

import { afterEach, describe, expect, expectTypeOf, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import type { RouteRecordInfo } from "vue-router";
import type { FixedRoutes, NoParams } from "../../src/project/routes";
import { answers, MEMBER, server } from "../server";
import { mountApp, unmountAll } from "./mount";

vi.mock("../../src/project/routes", async () => {
  const { House } = await import("@lucide/vue");
  const InvoicesView = defineComponent({
    render: () => h("p", { class: "invoices" }, "The invoices"),
  });
  return {
    PROJECT_ROUTES: [
      {
        path: "/invoices",
        name: "invoices",
        component: InvoicesView,
        meta: { title: "vue.status.title", admin: true },
      },
      {
        path: "/admin/rates",
        name: "rates",
        component: InvoicesView,
        meta: { title: "vue.status.title", admin: true, area: "admin" },
      },
    ],
    PROJECT_NAV: [{ name: "invoices", title: "vue.status.title", icon: House }],
    PROJECT_ADMIN_TILES: [{ name: "rates", route: "rates", icon: House }],
  };
});

afterEach(() => {
  unmountAll();
});

describe("the program's own views", () => {
  it("are routed and stand first in the sidebar, above System", async () => {
    const { wrapper } = await mountApp("/invoices");
    expect(wrapper.find(".invoices").text()).toBe("The invoices");
    const items = wrapper.findAll(".navbar-nav > li, .navbar-nav > a, .navbar-nav > .nav-item");
    expect(items[0]?.text()).toBe("Status");
    expect(items[0]?.find("a").attributes("href")).toContain("/invoices");
  });

  it("stay out of the sidebar and the address for a role that does not open them", async () => {
    server.use(answers.session(MEMBER));
    const { wrapper, router } = await mountApp("/invoices");
    expect(router.currentRoute.value.name).toBe("status");
    expect(wrapper.findAll(".navbar-nav a").map((link) => link.attributes("href"))).not.toContain(
      "/app/invoices",
    );
    expect(wrapper.find(".invoices").exists()).toBe(false);
  });

  it("below /admin/ follow Aquarium Core's tiles of the administration", async () => {
    const { wrapper } = await mountApp("/admin");
    const tiles = wrapper.findAll("main a").map((link) => link.attributes("href"));
    expect(tiles.at(-1)).toContain("/admin/rates");
    expect(tiles).toContain("/app/admin/users");
  });
});

describe("the sidebar and the tiles", () => {
  it("take only a view without parameters", () => {
    type Invoices = {
      invoices: RouteRecordInfo<"invoices", "/invoices", NoParams, NoParams>;
      invoice: RouteRecordInfo<
        "invoice",
        "/invoices/:invoice",
        { invoice: string },
        { invoice: string }
      >;
    };
    expectTypeOf<FixedRoutes<Invoices>>().toEqualTypeOf<"invoices">();
  });
});
