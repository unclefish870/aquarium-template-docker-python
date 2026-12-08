// The accesses from outside in the app (UI-18, SEC-09, block `external-access`): what the form sends for a new one,
// and the days the list shows, the time in their title. A new access expires after 90 days unless one chooses otherwise; the server
// names the roles it may have, each with whether it holds commands of the level `admin`, and the tokens are shown
// once, by the dialog of AccessSecret.vue, never again.
import { PAGES } from "../api/base";
import type { AccessList, NewAccessInput } from "../api/generated";

export type Access = AccessList["accesses"][number];
type AccessKind = NewAccessInput["kind"];
export type Offer = AccessList["offer"];

/** The choices of the expiry, in days or never; the server's offer names the one chosen first. */
export const EXPIRIES = [30, 90, 365, "never"] as const;
type Expiry = (typeof EXPIRIES)[number];

/** The address where a client gets its tokens with client credentials. */
export const TOKEN_PATH = PAGES.token;

export interface AccessForm {
  name: string;
  kind: AccessKind;
  role: string;
  expiry: Expiry;
}

/** A new form: a token, the first role offered, and the expiry the server offers if it is a choice, else 90 days. */
export function emptyForm(offer: Offer | undefined): AccessForm {
  const days = EXPIRIES.find((choice) => choice === offer?.days) ?? 90;
  return { name: "", kind: "token", role: offer?.roles[0]?.name ?? "", expiry: days };
}

/** What `new access` gets from the form; always for the signed-in user, which the server takes without `--user`. */
export function newAccessInput(form: AccessForm): NewAccessInput {
  return {
    name: form.name.trim(),
    kind: form.kind,
    role: form.role,
    ...(form.expiry === "never" ? { never: true } : { days: form.expiry }),
  };
}

/** Whether the chosen role holds commands of the level `admin`, which an access with it runs from outside. */
export function strongRole(offer: Offer | undefined, role: string): boolean {
  return offer?.roles.some((one) => one.name === role && one.admin_level) ?? false;
}

/** The host of the address an MCP connection's client came by, short enough for a column; the address if it is none. */
export function originHost(origin: string): string {
  try {
    return new URL(origin).host || origin;
  } catch {
    return origin;
  }
}

// Building a formatter is slow; each language's once.
const days = new Map<string, Intl.DateTimeFormat>();

/** The day of a time as the language writes it, without the time: the columns of the list stay narrow. */
export function dayOf(language: string, time: string): string {
  let format = days.get(language);
  if (format === undefined) {
    format = new Intl.DateTimeFormat(language, { dateStyle: "medium" });
    days.set(language, format);
  }
  return format.format(new Date(time));
}
