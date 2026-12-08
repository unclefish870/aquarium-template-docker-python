// What the account's role grants (UI-04), as the session names it: the commands of the catalog it may run, `null` for
// every one (the role admin). The app offers only what is granted: the views, their buttons and the palette's
// entries; the server checks every call again (UI-18). Accounts, roles and the program's settings stay with
// administrators, whatever a custom role grants.
import type { RouteMeta } from "vue-router";
import { type CommandInfo, commands } from "../api/generated";

export type CommandName = keyof typeof commands;

export interface Grants {
  /** The fixed role `admin`. */
  admin: boolean;
  /** The keys of the commands the role grants, such as `dir_job`; `null` for every one. */
  commands: readonly string[] | null;
}

/** What an account without a session may do: nothing. */
const NOTHING: Grants = { admin: false, commands: [] };

/** The key of a command, as the session names it: `dir job` is `dir_job`. */
export function keyOf(info: CommandInfo): string {
  return info.command.replace(" ", "_");
}

/** Whether the role grants the command. */
export function may(grants: Grants, name: CommandName): boolean {
  return grants.commands === null || grants.commands.includes(keyOf(commands[name]));
}

/** Whether the account may open a view: an administrator's only as one, one that needs a command with it. */
export function opens(meta: Pick<RouteMeta, "admin" | "needs">, grants: Grants): boolean {
  if (meta.admin === true) {
    return grants.admin;
  }
  return meta.needs === undefined || may(grants, meta.needs);
}

/** The grants of the signed-in account, from the session; nothing while it is not there. */
export function grantsOf(
  account: { admin: boolean; commands: string[] | null } | undefined,
): Grants {
  return account === undefined ? NOTHING : { admin: account.admin, commands: account.commands };
}
