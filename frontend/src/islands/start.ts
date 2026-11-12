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
