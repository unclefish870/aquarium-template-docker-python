// The entries of the command palette (STK-02): every view of the router, every command of the catalog that a view
// offers (`meta.commands`), and the actions the frame adds, such as the theme. Only what the account may use: views
// and commands for administrators only to administrators; the server checks every call again (UI-18). A command
// opens the view that offers it, where its form is; the palette never runs a command with arguments itself.
import Fuse from "fuse.js";
import type { RouteRecordNormalized, Router } from "vue-router";
import { type CommandInfo, commands } from "../api/generated";
import { THEMES, type Theme } from "./theme";

export interface PaletteEntry {
  id: string;
  /** What the palette shows and searches first. */
  label: string;
  /** A second line, searched too: the command as the CLI writes it, or what kind of entry it is. */
  detail: string;
  run: () => void;
}

export type CommandName = keyof typeof commands;

type Translate = (key: string, params?: Record<string, string>) => string;

/** Whether the account may run a command of this level: `read` and `operate` everyone, `admin` administrators. */
export function allowed(info: CommandInfo, admin: boolean): boolean {
  return info.level !== "admin" || admin;
}

/** The text key of a command, as the catalog names it: `import setting` is `command.import_setting`. */
export function commandText(info: CommandInfo): string {
  return `command.${info.command.replace(" ", "_")}.summary`;
}

/** The views the palette opens: named, with a title, without parameters (one job is reached from the list). */
function views(router: Router, admin: boolean): RouteRecordNormalized[] {
  return router
    .getRoutes()
    .filter((route) => route.name !== undefined && route.meta.title !== undefined)
    .filter((route) => !route.path.includes(":"))
    .filter((route) => route.meta.admin !== true || admin);
}

/** The views and the commands they offer. */
export function routeEntries(router: Router, admin: boolean, t: Translate): PaletteEntry[] {
  const entries: PaletteEntry[] = [];
  for (const route of views(router, admin)) {
    const open = () => void router.push({ name: route.name } as never);
    entries.push({
      id: `view:${String(route.name)}`,
      label: t(route.meta.title),
      detail: t("vue.palette.view"),
      run: open,
    });
    for (const name of route.meta.commands ?? []) {
      const info: CommandInfo = commands[name];
      if (allowed(info, admin)) {
        entries.push({
          id: `command:${String(route.name)}:${info.command}`,
          label: t(commandText(info)),
          detail: info.command,
          run: open,
        });
      }
    }
  }
  return entries;
}

/** The entries that match the query, best first; all of them without a query. */
export function search(entries: readonly PaletteEntry[], query: string): PaletteEntry[] {
  const words = query.trim();
  if (words === "") {
    return [...entries];
  }
  const fuse = new Fuse(entries, {
    keys: [
      { name: "label", weight: 2 },
      { name: "detail", weight: 1 },
    ],
    threshold: 0.4,
    ignoreLocation: true,
  });
  return fuse.search(words).map((found) => found.item);
}

/**
 * The theme as three entries, each with its command line for the account; the palette runs them at once, they take
 * nothing but the choice.
 */
export function themeEntries(
  t: Translate,
  account: string,
  choose: (theme: Theme) => void,
): PaletteEntry[] {
  return THEMES.map((theme) => ({
    id: `theme:${theme}`,
    label: t(`vue.theme.${theme}`),
    detail: `${commands.set.command} ui.theme ${theme} --user ${account}`,
    run: () => choose(theme),
  }));
}
