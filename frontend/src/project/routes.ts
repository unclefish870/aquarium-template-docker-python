// The views of the program's own modules: a file of the project, not of Aquarium Core (QUA-14). router.ts adds
// PROJECT_ROUTES to its routes and ProjectRouteMap to its typed names; the sidebar (AppNav.vue) shows PROJECT_NAV
// above "System", each entry only for an account whose role opens its view (UI-04, UI-05). A new view, for example
// the list of invoices:
//
//   export type ProjectRouteMap = {
//     invoices: RouteRecordInfo<"invoices", "/invoices", NoParams, NoParams>;
//   };
//   export const PROJECT_ROUTES: readonly RouteRecordRaw[] = [
//     {
//       path: "/invoices",
//       name: "invoices",
//       component: () => import("../invoices/InvoicesView.vue"),
//       meta: { title: "vue.<module>.title", needs: "dirInvoice", commands: ["dirInvoice", "newInvoice"] },
//     },
//   ];
//   export const PROJECT_NAV: readonly ProjectNavEntry[] = [
//     { name: "invoices", title: "vue.<module>.title", icon: ReceiptText },
//   ];
//
// A view below /admin/ (`meta.area: "admin"`) gets a tile of the administration (AdminView.vue) in
// PROJECT_ADMIN_TILES instead, with its texts under vue.admin.tiles.<name>. Its address also goes into
// tests/support/project_pages.py, so that the checks of every page reach it.
import type { Component } from "vue";
import type { RouteRecordRaw } from "vue-router";

/** A route without parameters, as RouteRecordInfo takes it. */
export type NoParams = Record<never, never>;

/** The names, addresses and parameters of the project's views, as RouteNamedMap has them. */
export type ProjectRouteMap = NoParams;

/** The names of a route map whose routes take no parameter: only those can stand in the sidebar or as a tile. */
export type FixedRoutes<Map> = {
  [Name in keyof Map]: Map[Name] extends { params: infer Params }
    ? [keyof Params] extends [never]
      ? Name
      : never
    : never;
}[keyof Map];

/** An entry of the sidebar above "System". */
export interface ProjectNavEntry {
  /** The name of the view's route, one without parameters. */
  readonly name: FixedRoutes<ProjectRouteMap>;
  /** The key of its title in the texts. */
  readonly title: string;
  /** Its Lucide icon. */
  readonly icon: Component;
}

/** A tile of the administration (AdminView.vue) for a view of the project below /admin/. */
export interface ProjectAdminTile {
  /** Its name: its title and text are vue.admin.tiles.<name>.title and .text. */
  readonly name: string;
  /** The name of the view's route, one without parameters. */
  readonly route: FixedRoutes<ProjectRouteMap>;
  /** Its Lucide icon. */
  readonly icon: Component;
}

/** The project's views, each with its meta as the routes of router.ts have it. */
export const PROJECT_ROUTES: readonly RouteRecordRaw[] = [];

/** The project's views in the sidebar, in this order above "System". */
export const PROJECT_NAV: readonly ProjectNavEntry[] = [];

/** The project's views below /admin/, as tiles after Aquarium Core's in the administration. */
export const PROJECT_ADMIN_TILES: readonly ProjectAdminTile[] = [];
