// The entries of the command palette (STK-02): views and the commands they offer by permission, the search with
// Fuse.js, the theme's entries; the initials of the avatar.
import { describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { commands } from "../../src/api/generated";
import { allowed, commandText, routeEntries, search, themeEntries } from "../../src/app/palette";
import { initialsOf } from "../../src/components/InitialsAvatar.vue";

const View = defineComponent({ template: "<p />" });
const t = (key: string) => `<${key}>`;

function router() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", name: "status", component: View, meta: { title: "vue.status.title" } },
      {
        path: "/jobs",
        name: "events",
        component: View,
        meta: { title: "vue.app.events", commands: ["dirJob", "stopJob", "backup"] },
      },
      {
        path: "/admin",
        name: "api",
        component: View,
        meta: { title: "vue.keys.title", admin: true },
      },
      { path: "/:unknown(.*)*", redirect: "/" },
    ],
  });
}

describe("the command palette's entries", () => {
  it("lets every account run read and operate commands, administrators also admin ones", () => {
    expect(allowed(commands.dirJob, false)).toBe(true);
    expect(allowed(commands.stopJob, false)).toBe(true);
    expect(allowed(commands.backup, false)).toBe(false);
    expect(allowed(commands.backup, true)).toBe(true);
    expect(commandText(commands.importSetting)).toBe("command.import_setting.summary");
    expect(commandText(commands.newTwoFactor)).toBe("command.new_two-factor.summary"); // aquarium:block two-factor
  });

  it("lists the views and their commands an account may use", () => {
    const member = routeEntries(router(), false, t).map((entry) => [entry.label, entry.detail]);
    expect(member).toEqual([
      ["<vue.status.title>", "<vue.palette.view>"],
      ["<vue.app.events>", "<vue.palette.view>"],
      ["<command.dir_job.summary>", "dir job"],
      ["<command.stop_job.summary>", "stop job"],
    ]);
    const admin = routeEntries(router(), true, t).map((entry) => entry.detail);
    expect(admin).toEqual([
      "<vue.palette.view>",
      "<vue.palette.view>",
      "dir job",
      "stop job",
      "backup",
      "<vue.palette.view>",
    ]);
  });

  it("opens the view that offers a command", async () => {
    const routes = router();
    const entry = routeEntries(routes, true, t).find((found) => found.detail === "stop job");
    entry?.run();
    await vi.waitFor(() => expect(routes.currentRoute.value.name).toBe("events"));
  });

  it("finds entries by a part of their label or command, with typing errors, best first", () => {
    const entries = routeEntries(
      router(),
      true,
      (key) => ({ "vue.app.events": "Events", "vue.status.title": "Status" })[key] ?? key,
    );
    expect(search(entries, "")).toHaveLength(entries.length);
    expect(search(entries, "stop")[0]?.detail).toBe("stop job");
    expect(search(entries, "evnts")[0]?.label).toBe("Events");
    expect(search(entries, "zzzz")).toEqual([]);
  });

  it("offers the three themes as the command line set for the own account", () => {
    const choose = vi.fn();
    const entries = themeEntries(t, "ada", choose);
    expect(entries.map((entry) => entry.detail)).toEqual([
      "set ui.theme light --user ada",
      "set ui.theme dark --user ada",
      "set ui.theme system --user ada",
    ]);
    entries[1]?.run();
    expect(choose).toHaveBeenCalledWith("dark");
  });
});

describe("the initials of an account", () => {
  it("takes the first letters of the first two words", () => {
    expect(initialsOf("ada")).toBe("A");
    expect(initialsOf("ada.lovelace")).toBe("AL");
    expect(initialsOf("grace brewster hopper")).toBe("GB");
    expect(initialsOf("émile_zola")).toBe("ÉZ");
    expect(initialsOf("--")).toBe("?");
  });
});
