// Vue Router only on the app level (UI-09). Every address below the base shows a view; the server answers
// all of them with the same page, so a reload keeps the view.
import { createRouter, createWebHistory, type Router, type RouterHistory } from "vue-router";
import EventsView from "./views/EventsView.vue";
import OverviewView from "./views/OverviewView.vue";

export function createAppRouter(
  base: string,
  history: RouterHistory = createWebHistory(base),
): Router {
  return createRouter({
    history,
    routes: [
      { path: "/", name: "overview", component: OverviewView },
      { path: "/events", name: "events", component: EventsView },
      { path: "/:unknown(.*)*", redirect: { name: "overview" } },
    ],
  });
}
