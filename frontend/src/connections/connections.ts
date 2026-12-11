// The connections to services outside the program in the app (UI-20): the state of each
// service the program needs, what the forms send, and what a new webhook sends. The secret of a connection is only
// ever sent, never read back; a webhook's secret comes back once, when it is created.
import type {
  ConnectionCheck,
  ConnectionList,
  EditConnectionInput,
  NewConnectionInput,
  NewWebhookInput,
  WebhookList,
} from "../api/generated";
import type { Tone } from "../components/tone";

export type Connection = ConnectionList["connections"][number];
export type OfferedNeed = ConnectionList["offer"]["needs"][number];
export type Webhook = WebhookList["webhooks"][number];
export type Check = Pick<ConnectionCheck, "reachable" | "ms">;
type Auth = NonNullable<EditConnectionInput["auth"]>;

/** How far a connection is, in one word for a badge: the last part of its text key, and its tone. */
export function stateOf(connection: Connection): { key: string; tone: Tone } {
  if (!connection.set_up) {
    return { key: "not_set_up", tone: "secondary" };
  }
  if (connection.secret === "missing") {
    return { key: "secret_missing", tone: "warning" };
  }
  if (connection.secret === "unreadable") {
    return { key: "secret_unreadable", tone: "danger" };
  }
  if (connection.kind === "sftp" && connection.host_key === null) {
    return { key: "host_key_missing", tone: "warning" };
  }
  if (connection.without_tls) {
    return { key: "without_tls", tone: "warning" };
  }
  return { key: "ready", tone: "success" };
}

/** What the last check of a connection found: whether it answered and how fast; `null` without a check. */
export function answerOf(check: Check | undefined): { reachable: boolean; ms: number } | null {
  if (check === undefined || check.reachable === null) {
    return null;
  }
  return { reachable: check.reachable, ms: check.ms ?? 0 };
}

export interface EditForm {
  url: string;
  auth: Auth;
  header: string;
  timeout: number;
  hostKey: string;
}

export interface NewConnectionForm extends EditForm {
  name: string;
  need: string;
}

/** The form of a connection, filled with its values, or with the first way it may sign in. */
export function editForm(connection: Connection): EditForm {
  return {
    url: connection.base_url ?? "",
    auth: connection.auth ?? connection.auth_offered[0] ?? "none",
    header: connection.header ?? "",
    timeout: connection.timeout_seconds,
    hostKey: connection.host_key ?? "",
  };
}

/**
 * What `edit connection` gets from the form; a header only for the way that has one, a host key only for an SFTP
 * server and only when one was typed (an empty field keeps the pinned key while the server stays the same).
 */
export function editInput(name: string, form: EditForm, sftp = false): EditConnectionInput {
  const hostKey = form.hostKey.trim();
  return {
    name,
    url: form.url.trim(),
    auth: form.auth,
    ...(form.auth === "header" ? { header: form.header.trim() } : {}),
    timeout: form.timeout,
    ...(sftp && hostKey !== "" ? { host_key: hostKey } : {}),
  };
}

/** An empty form for a new named connection of a `multiple` need. */
export function newConnectionForm(need: OfferedNeed): NewConnectionForm {
  return {
    name: "",
    need: need.name,
    url: "",
    auth: need.auth_offered[0] ?? "none",
    header: "",
    timeout: 30,
    hostKey: "",
  };
}

/** What `new connection` gets from the form; a header only for the way that has one. */
export function newConnectionInput(form: NewConnectionForm): NewConnectionInput {
  return {
    name: form.name.trim(),
    need: form.need,
    url: form.url.trim(),
    auth: form.auth,
    ...(form.auth === "header" ? { header: form.header.trim() } : {}),
    timeout: form.timeout,
  };
}

export interface WebhookForm {
  name: string;
  url: string;
  events: string[];
}

/** An empty form of a new webhook. */
export function emptyWebhook(): WebhookForm {
  return { name: "", url: "", events: [] };
}

/** What `new webhook` gets from the form: the events in the order they are offered, separated by commas. */
export function webhookInput(form: WebhookForm, offered: readonly string[]): NewWebhookInput {
  return {
    name: form.name.trim(),
    url: form.url.trim(),
    events: offered.filter((event) => form.events.includes(event)).join(","),
  };
}
