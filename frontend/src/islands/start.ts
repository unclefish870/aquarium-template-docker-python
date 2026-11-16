// What Django gives an island to start with (UI-03, web/islands.py): the texts it shows, the name of the CSRF cookie,
// and what the island itself needs. They lie in the page as JSON (`#island-start`), which no browser runs, so the
// CSP stays as strict as the app's.
import type { Texts } from "../texts";

/** What every island gets. */
export interface Start {
  language: string;
  texts: Texts["texts"];
  csrf_cookie: string;
  program: string;
}

/** The sign-in: where it leads afterwards. */
export interface SignInStart extends Start {
  next: string;
}

/** The setup: how the first account comes (the setting `password_setup`), the backups it can restore instead, a restore that runs. */
export interface SetupStart extends Start {
  mode: "code" | "first_visit" | "terminal";
  backups: string[];
  /** The fingerprint of each backup that another key than this installation's signed, by name. */
  other_keys: Record<string, string>;
  /** The backups that hold an external database while none is set up here: only /config comes back. */
  without_database: string[];
  minimum: number;
  job: number | null;
}

/** Why the browser is signed out, as the API's 401 tells it. */
type SignOutReason = "signed-out" | "expired" | "password" | "removed";

/** Signed out: why, the sign-in to open, after how many seconds. */
export interface SignedOutStart extends Start {
  reason: SignOutReason;
  login: string;
  seconds: number;
}

// aquarium:begin block external-access
/** A role the user may give the MCP client, and whether it holds commands of the level `admin`. */
interface ConsentRole {
  name: string;
  admin_level: boolean;
}

/** The consent page of an MCP client: who asks, where it sends the user back, what the form sends back unchanged. */
export interface ConsentStart extends Start {
  client: string;
  host: string;
  /** The host of the MCP server the client gets a token for: this program's, by one of its names. */
  resource: string;
  /** The address of the client's metadata document an administrator allowed; `null` for one that registered itself. */
  origin: string | null;
  user: string;
  roles: ConsentRole[];
  days: number;
  /** The name of the user's connection with this client that allowing replaces. */
  replaces: string | null;
  confirmed: boolean;
  confirmation_minutes: number;
  action: string;
  form: Record<string, string>;
}

// aquarium:end block external-access
/** The start values of the page, `null` without them. */
export function readStart(page: Document): Start | null {
  const found = page.getElementById("island-start");
  if (found === null) {
    return null;
  }
  try {
    return JSON.parse(found.textContent ?? "") as Start;
  } catch {
    return null;
  }
}
