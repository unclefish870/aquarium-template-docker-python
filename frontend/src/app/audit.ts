// The audit log (LOG-14) as the audit view shows it: who changed what through which way, and each changed value
// before and after. A short value shows word by word; a long or multi-line one, such as a schedule's command line,
// in the diff view.
import type { AuditList } from "../api/generated";

export type AuditEntry = AuditList["entries"][number];
export type AuditChange = AuditEntry["changes"][number];
export type Way = AuditEntry["way"];

export const WAYS: readonly Way[] = ["cli", "web", "api", "mcp", "schedule"];

/** Up to this many characters a value counts as short. */
const SHORT = 60;

/** A command key in the words of the command line: `del_user` is `del user`. */
export function commandWords(key: string): string {
  return key.replace("_", " ");
}

/** Whether a change needs the diff view: one of its values is long or has more than one line. */
export function long(change: AuditChange): boolean {
  return [change.before, change.after].some(
    (value) => value !== null && (value.length > SHORT || value.includes("\n")),
  );
}

/** Who ran it, how and when, in words; a terminal has no account and only one way, an access from outside its name. */
export function origin(
  entry: AuditEntry,
  t: (key: string) => string,
  format: (value: Date) => string,
): string {
  const way = entry.actor === null && entry.way === "cli" ? [] : [t(`vue.audit.ways.${entry.way}`)];
  const who = entry.actor ?? t("audit.terminal");
  const named = entry.access === null ? who : `${who} (${entry.access})`;
  return [named, ...way, format(new Date(entry.at))].join(" · ");
}

/** The arguments as `name=value`, without the empty ones and switches that are off. */
export function argumentText(entry: AuditEntry): string {
  return Object.entries(entry.arguments)
    .filter(([, value]) => value !== null && value !== false)
    .map(([name, value]) => `${name}=${String(value)}`)
    .join(" ");
}
