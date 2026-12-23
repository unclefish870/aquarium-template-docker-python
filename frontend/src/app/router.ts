// Vue Router only on the app level (UI-09), with typed routes: `vue-tsc` checks every route name and its
// parameters against RouteNamedMap below. Every address below /app/ shows a view; the server answers all of them
// with the same page, so a reload keeps the view. A view opens only for an account whose role grants it (UI-04,
// rights.ts): the management of accounts, roles and settings for administrators, the others with the command they
// need; the server checks every call again (UI-18). The administration's views live below /admin/, reached through
// the tiles of the administration view, and lead back to it (`meta.area`); a view of the signed-in user's profile below
// /account/ leads back to the profile likewise. A change of view cross-fades where the browser can (transitions.ts).
import { useQueryCache } from "@pinia/colada";
import {
  createRouter,
  createWebHistory,
  type RouteRecordInfo,
  type Router,
  type RouterHistory,
} from "vue-router";
import { address, PAGES } from "../api/base";
import ConnectionsView from "../connections/ConnectionsView.vue";
import AccessesView from "../outside/AccessesView.vue"; // aquarium:block external-access
import AllAccessesView from "../outside/AllAccessesView.vue"; // aquarium:block external-access
import { type NoParams, PROJECT_ROUTES, type ProjectRouteMap } from "../project/routes";
import UserSecretsView from "../user-secrets/UserSecretsView.vue"; // aquarium:block user-secrets
import { type CommandName, grantsOf, opens } from "./rights";
import { sessionQuery } from "./session";
import { useViewTransitions } from "./transitions";
import AboutView from "./views/AboutView.vue";
import AccountView from "./views/AccountView.vue";
import AdminView from "./views/AdminView.vue";
import AuditView from "./views/AuditView.vue";
import BackupsView from "./views/BackupsView.vue";
import EventsView from "./views/EventsView.vue";
import JobsView from "./views/JobsView.vue";
import JobView from "./views/JobView.vue";
import MetricsView from "./views/MetricsView.vue";
import RolesView from "./views/RolesView.vue";
import SchedulesView from "./views/SchedulesView.vue";
import SettingsView from "./views/SettingsView.vue";
import StatusView from "./views/StatusView.vue";
import UsersView from "./views/UsersView.vue";

/** The app's address, as Django's urls.py has it, without the base path (base.ts). */
export const BASE = PAGES.app;

declare module "vue-router" {
  interface TypesConfig {
    // The frame's views, and the project's own (project/routes.ts).
    RouteNamedMap: ProjectRouteMap & {
      status: RouteRecordInfo<"status", "/", NoParams, NoParams>;
      jobs: RouteRecordInfo<"jobs", "/jobs", NoParams, NoParams>;
      job: RouteRecordInfo<"job", "/jobs/:job", { job: number | string }, { job: string }>;
      schedules: RouteRecordInfo<"schedules", "/schedules", NoParams, NoParams>;
      backups: RouteRecordInfo<"backups", "/backups", NoParams, NoParams>;
      account: RouteRecordInfo<"account", "/account", NoParams, NoParams>;
      about: RouteRecordInfo<"about", "/about", NoParams, NoParams>;
      admin: RouteRecordInfo<"admin", "/admin", NoParams, NoParams>;
      users: RouteRecordInfo<"users", "/admin/users", NoParams, NoParams>;
      roles: RouteRecordInfo<"roles", "/admin/roles", NoParams, NoParams>;
      audit: RouteRecordInfo<"audit", "/admin/audit", NoParams, NoParams>;
      events: RouteRecordInfo<"events", "/admin/events", NoParams, NoParams>;
      metrics: RouteRecordInfo<"metrics", "/admin/metrics", NoParams, NoParams>;
      settings: RouteRecordInfo<"settings", "/settings", NoParams, NoParams>;
      // aquarium:begin block external-access
      accesses: RouteRecordInfo<"accesses", "/account/accesses", NoParams, NoParams>;
      allAccesses: RouteRecordInfo<"allAccesses", "/admin/accesses", NoParams, NoParams>;
      api: RouteRecordInfo<"api", "/admin/api", NoParams, NoParams>;
      // aquarium:end block external-access
      // aquarium:begin block user-secrets
      userSecrets: RouteRecordInfo<"userSecrets", "/account/access-data", NoParams, NoParams>;
      // aquarium:end block user-secrets
      connections: RouteRecordInfo<"connections", "/admin/connections", NoParams, NoParams>;
      styleguide: RouteRecordInfo<"styleguide", "/styleguide", NoParams, NoParams>;
    };
  }

  interface RouteMeta {
    /** The key of the view's title, for the heading and the browser's tab. */
    title: string;
    /** Only administrators may open it: the management of accounts, roles and settings. */
    admin?: boolean;
    /** The command the account's role must grant to open it. */
    needs?: CommandName;
    /** The view belongs to the administration or to the signed-in user's profile; its head leads back there. */
    area?: "admin" | "account";
    /** The catalog's commands the view offers; the command palette leads to the view for them. */
    commands?: readonly CommandName[];
  }
}

export function createAppRouter(history: RouterHistory = createWebHistory(address(BASE))): Router {
  const router = createRouter({
    history,
    routes: [
      {
        path: "/",
        name: "status",
        component: StatusView,
        meta: { title: "vue.status.title", commands: ["status"] },
      },
      {
        path: "/jobs",
        name: "jobs",
        component: JobsView,
        meta: {
          title: "vue.jobs.title",
          commands: ["dirJob", "exportJob", "stopJob", "contJob", "retryJob"],
        },
      },
      {
        path: "/jobs/:job(\\d+)",
        name: "job",
        component: JobView,
        meta: { title: "vue.jobs.one", commands: ["typeJob"] },
      },
      {
        path: "/schedules",
        name: "schedules",
        component: SchedulesView,
        meta: {
          title: "vue.schedules.title",
          commands: [
            "dirSchedule",
            "exportSchedule",
            "newSchedule",
            "editSchedule",
            "holdSchedule",
            "unholdSchedule",
            "delSchedule",
            "runSchedule",
          ],
        },
      },
      {
        path: "/backups",
        name: "backups",
        component: BackupsView,
        meta: {
          title: "vue.backups.title",
          needs: "dirBackup",
          commands: ["dirBackup", "exportBackup", "backup", "verify", "restore"],
        },
      },
      {
        path: "/account",
        name: "account",
        component: AccountView,
        meta: {
          title: "vue.account.title",
          commands: [
            "editPassword",
            "set",
            // aquarium:begin block two-factor
            "newTwoFactor",
            "delTwoFactor",
            // aquarium:end block two-factor
          ],
        },
      },
      {
        path: "/about",
        name: "about",
        component: AboutView,
        meta: { title: "vue.about.title" },
      },
      {
        path: "/admin",
        name: "admin",
        component: AdminView,
        // Open to every account; its tiles are the views the account may open (AdminView.vue).
        meta: { title: "vue.admin.title" },
      },
      {
        path: "/admin/users",
        name: "users",
        component: UsersView,
        meta: {
          title: "vue.users.title",
          admin: true,
          area: "admin",
          commands: [
            "dirUser",
            "exportUser",
            "newUser",
            "editPassword",
            "editUser",
            "delUser",
            "delTwoFactor", // aquarium:block two-factor
          ],
        },
      },
      {
        path: "/admin/roles",
        name: "roles",
        component: RolesView,
        meta: {
          title: "vue.roles.title",
          admin: true,
          area: "admin",
          commands: [
            "dirRole",
            "exportRole",
            "typeRole",
            "newRole",
            "editRole",
            "renRole",
            "delRole",
          ],
        },
      },
      {
        path: "/admin/audit",
        name: "audit",
        component: AuditView,
        meta: {
          title: "vue.audit.title",
          needs: "dirAudit",
          area: "admin",
          commands: ["dirAudit", "exportAudit"],
        },
      },
      {
        path: "/admin/events",
        name: "events",
        component: EventsView,
        meta: { title: "vue.app.events", admin: true, area: "admin" },
      },
      {
        path: "/admin/metrics",
        name: "metrics",
        component: MetricsView,
        meta: {
          title: "vue.metrics.title",
          needs: "dirMetric",
          area: "admin",
          commands: ["dirMetric", "exportMetric"],
        },
      },
      {
        path: "/settings",
        name: "settings",
        component: SettingsView,
        meta: {
          title: "vue.settings.title",
          admin: true,
          commands: ["set", "exportSetting", "importSetting"],
        },
      },
      // aquarium:begin block external-access
      {
        path: "/account/accesses",
        name: "accesses",
        component: AccessesView,
        meta: {
          title: "vue.accesses.title",
          area: "account",
          commands: ["dirAccess", "exportAccess", "newAccess", "delAccess"],
        },
      },
      {
        path: "/admin/accesses",
        name: "allAccesses",
        component: AllAccessesView,
        meta: {
          title: "vue.accesses.all_title",
          admin: true,
          area: "admin",
          commands: ["dirAccess", "exportAccess", "delAccess"],
        },
      },
      {
        path: "/admin/api",
        name: "api",
        component: () => import("../api-docs/ApiView.vue"),
        meta: { title: "vue.api.title", admin: true, area: "admin" },
      },
      // aquarium:end block external-access
      // aquarium:begin block user-secrets
      {
        path: "/account/access-data",
        name: "userSecrets",
        component: UserSecretsView,
        meta: {
          title: "vue.user_secrets.title",
          area: "account",
          commands: ["dirUserSecret", "exportUserSecret", "editUserSecret", "delUserSecret"],
        },
      },
      // aquarium:end block user-secrets
      {
        path: "/admin/connections",
        name: "connections",
        component: ConnectionsView,
        meta: {
          title: "vue.connections.title",
          admin: true,
          area: "admin",
          commands: [
            "dirConnection",
            "exportConnection",
            "typeConnection",
            "editConnection",
            "editConnectionSecret",
            "delConnection",
            "dirWebhook",
            "exportWebhook",
            "newWebhook",
            "delWebhook",
            "runWebhook",
          ],
        },
      },
      // The views of the program's own modules (project/routes.ts).
      ...PROJECT_ROUTES,
      // The workbench (UI-12), only in a build of the dev container, whose server answers its address too.
      ...(__WORKBENCH__
        ? [
            {
              path: "/styleguide",
              name: "styleguide" as const,
              component: () => import("../workbench/WorkbenchView.vue"),
              meta: { title: "vue.workbench.title" },
            },
          ]
        : []),
      { path: "/:unknown(.*)*", redirect: { name: "status", params: {} } },
    ],
  });
  router.beforeEach(async (to) => {
    if (to.meta.admin !== true && to.meta.needs === undefined) {
      return true;
    }
    const cache = useQueryCache();
    const found = await cache.refresh(cache.ensure(sessionQuery));
    return opens(to.meta, grantsOf(found.data?.account)) || { name: "status" };
  });
  useViewTransitions(router);
  return router;
}
