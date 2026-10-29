// Vue Router only on the app level (UI-09), with typed routes: `vue-tsc` checks every route name and its
// parameters against RouteNamedMap below. Every address below /app/ shows a view; the server answers all of them
// with the same page, so a reload keeps the view. Administration views only for administrators; the server checks
// every call of theirs again (UI-18).
import { useQueryCache } from "@pinia/colada";
import {
  createRouter,
  createWebHistory,
  type RouteRecordInfo,
  type Router,
  type RouterHistory,
} from "vue-router";
import type { CommandName } from "./palette";
import { sessionQuery } from "./session";
import EventsView from "./views/EventsView.vue";
import OverviewView from "./views/OverviewView.vue";

/** The app's address, as Django's urls.py has it. */
export const BASE = "/app/";

type NoParams = Record<never, never>;

declare module "vue-router" {
  interface TypesConfig {
    RouteNamedMap: {
      overview: RouteRecordInfo<"overview", "/", NoParams, NoParams>;
      events: RouteRecordInfo<"events", "/events", NoParams, NoParams>;
      // aquarium:begin block api-docs
      api: RouteRecordInfo<"api", "/admin/api", NoParams, NoParams>;
      // aquarium:end block api-docs
    };
  }

  interface RouteMeta {
    /** The key of the view's title, for the heading and the browser's tab. */
    title: string;
    /** Only administrators may open it. */
    admin?: boolean;
    /** The catalog's commands the view offers; the command palette leads to the view for them. */
    commands?: readonly CommandName[];
  }
}

export function createAppRouter(history: RouterHistory = createWebHistory(BASE)): Router {
  const router = createRouter({
    history,
    routes: [
      { path: "/", name: "overview", component: OverviewView, meta: { title: "vue.app.overview" } },
      {
        path: "/events",
        name: "events",
        component: EventsView,
        meta: { title: "vue.app.events", admin: true },
      },
      // aquarium:begin block api-docs
      {
        path: "/admin/api",
        name: "api",
        component: () => import("../api-docs/ApiView.vue"),
        meta: { title: "vue.api.title", admin: true },
      },
      // aquarium:end block api-docs
      { path: "/:unknown(.*)*", redirect: { name: "overview" } },
    ],
  });
  router.beforeEach(async (to) => {
    if (to.meta.admin !== true) {
      return true;
    }
    const cache = useQueryCache();
    const found = await cache.refresh(cache.ensure(sessionQuery));
    return found.data?.account.admin === true || { name: "overview" };
  });
  return router;
}
