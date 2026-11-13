// The entries of the command palette (STK-02): every view of the router, every command of the catalog that a view
// offers (`meta.commands`), and the actions the frame adds, such as the theme. Only what the account's role grants
// (rights.ts, UI-04): the views it may open and the commands it may run; the server checks every call again (UI-18).
// A command opens the view that offers it, where its form is; the palette never runs a command with arguments itself.
import Fuse from "fuse.js";
import type { RouteRecordNormalized, Router } from "vue-router";
import { type CommandInfo, commands } from "../api/generated";
import { type Grants, may, opens } from "./rights";
import { THEMES, type Theme } from "./theme";

export interface PaletteEntry {
  id: string;
  /** What the palette shows and searches first. */
  label: string;
  /** A second line, searched too: the command as the CLI writes it, or what kind of entry it is. */
  detail: string;
  run: () => void;
}

type Translate = (key: string, params?: Record<string, string>) => string;

/** The text key of a command, as the catalog names it: `import setting` is `command.import_setting`. */
export function commandText(info: CommandInfo): string {
  return `command.${info.command.replace(" ", "_")}.summary`;
}

/** The views the palette opens: named, with a title, without parameters (one job is reached from the list). */
function views(router: Router, grants: Grants): RouteRecordNormalized[] {
  return router
    .getRoutes()
    .filter((route) => route.name !== undefined && route.meta.title !== undefined)
    .filter((route) => !route.path.includes(":"))
    .filter((route) => opens(route.meta, grants));
}

/** The views and the commands they offer. */
export function routeEntries(router: Router, grants: Grants, t: Translate): PaletteEntry[] {
  const entries: PaletteEntry[] = [];
  for (const route of views(router, grants)) {
    const open = () => void router.push({ name: route.name } as never);
    entries.push({
      id: `view:${String(route.name)}`,
      label: t(route.meta.title),
      detail: t("vue.palette.view"),
      run: open,
    });
    for (const name of route.meta.commands ?? []) {
      const info: CommandInfo = commands[name];
      if (may(grants, name)) {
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
