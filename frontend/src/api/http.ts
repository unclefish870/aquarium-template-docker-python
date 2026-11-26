// The one place that talks to the server (UI-08): the generated client (generated.ts) calls it for every
// endpoint of the API (UI-18). Changing calls carry the CSRF token, a versioned change its `If-Match`; an
// error answer becomes an `ApiError` with the server's `ErrorReport`. A reading call sends the `ETag` of its
// last answer, so that polling an unchanged address costs a `304` and gives the same object again (UI-02). Every
// call tells whether it reached the program, found it in maintenance or failed on the way, so that the app can say
// so (UI-05). Every address goes below the program's base path behind a reverse proxy (base.ts, SEC-07).
import { address, PAGES } from "./base";

/** An error as the API reports it, the same as `--json` of the CLI. */
export interface ErrorReport {
  message: string;
  exit_code: number;
  error_id: string | null;
  argument: string | null;
}

/** A call the server refused or could not carry out. */
export class ApiError extends Error {
  readonly status: number;
  readonly report: ErrorReport | null;
  /** The seconds until the call may come again, from `Retry-After` (429, 503). */
  readonly retryAfter: number | null;

  constructor(status: number, report: ErrorReport | null, retryAfter: number | null = null) {
    super(report?.message ?? `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.report = report;
    this.retryAfter = retryAfter;
  }
}

// The last answers of reading addresses with their ETag, at most this many, the oldest dropped first. The
// server's answers are `no-store`, so the browser keeps none itself.
const REMEMBERED = 50;
const remembered = new Map<string, { etag: string; body: unknown }>();

/**
 * How a call ended: it reached the program, the program restores a backup (`503`), the program recovers and the
 * steward in front of it gave up waiting (`503` with its problem JSON, DAT-11), or it never got there.
 */
export type Reach = "reached" | "maintenance" | "recovering" | "unreached";

let signedOut: (reason: string) => void = () => undefined;
let reached: (how: Reach, requestId: string | null) => void = () => undefined;

// What a proxy in front answers while the program is not there (SEC-07): no answer of the program itself.
const UNREACHED = new Set([502, 504]);
// The program's answer to every call while it restores a backup (UI-03); no command answers it.
const MAINTENANCE = 503;
// The steward's own answer after waiting a minute for the program (RFC 9457 problem JSON, entrypoints/web/steward.py).
const PROBLEM = "application/problem+json";

// The header of a `401` that tells why the session ended (UI-03); without it, it expired.
const SIGNED_OUT_HEADER = "X-Aquarium-Signed-Out";
const EXPIRED = "expired";

// Once this tab signs out itself, a `401` of a call still on its way is that sign-out and no ended session: the
// sign-out's own page follows and says so (UI-03), and no page of an expired session may come before it.
let leaving = false;

/** What happens when the server answers `401`: the session ended (UI-05), with the reason. Every call still fails. */
export function onSignedOut(handler: (reason: string) => void): void {
  signedOut = handler;
  leaving = false;
}

/** This tab signs out itself (UI-05): from now on, a `401` leaves the way to the sign-out's page. */
export function signingOut(): void {
  leaving = true;
}

function ended(reason: string): void {
  if (!leaving) {
    signedOut(reason);
  }
}

/** What happens after every call: how it ended, with the request ID the steward gave it. */
export function onReached(handler: (how: Reach, requestId: string | null) => void): void {
  reached = handler;
}

/** Whether the program answers `/health` with "healthy" (UI-02); `false` when it cannot be reached. */
export async function healthy(): Promise<boolean> {
  try {
    const response = await fetch(address(PAGES.health), {
      cache: "no-store",
      credentials: "same-origin",
    });
    return response.ok;
  } catch {
    return false;
  }
}

/** Forgets every remembered answer, for example at the end of a test. */
export function forgetAnswers(): void {
  remembered.clear();
}

/** What a single call may add. */
export interface CallOptions {
  /** The version of the record the change was read at (`If-Match`). */
  ifMatch?: number;
  /** Ends the call early, for example when a view closes. */
  signal?: AbortSignal;
  /** The browser finishes the call even when the page closes, as for the web vitals. */
  keepalive?: boolean;
}

export type Method = "GET" | "POST" | "DELETE";
/** The arguments of a call; lists of records only in the body of a `POST`, such as the web vitals. */
export type Values = Readonly<
  Record<
    string,
    string | number | boolean | null | undefined | readonly Readonly<Record<string, unknown>>[]
  >
>;

/** The CSRF token from the session's cookie (SEC-08); empty if the cookie is missing. */
export function csrfToken(cookie: string, cookies: string = document.cookie): string {
  for (const part of cookies.split(";")) {
    const [name, ...value] = part.trim().split("=");
    if (name === cookie) {
      return decodeURIComponent(value.join("="));
    }
  }
  return "";
}

/** The address with the arguments in the query, as `GET` and `DELETE` take them. */
export function withQuery(path: string, input: Values): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(input)) {
    if (value !== undefined && value !== null) {
      query.set(name, String(value));
    }
  }
  const text = query.toString();
  return text === "" ? path : `${path}?${text}`;
}

/** Calls the API of the program whose CSRF cookie is named `csrfCookie`. */
export function client(csrfCookie: string) {
  async function call<T>(
    method: Method,
    path: string,
    input: Values = {},
    options: CallOptions = {},
  ): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    const post = method === "POST";
    if (post) {
      headers["Content-Type"] = "application/json";
    }
    if (method !== "GET") {
      headers["X-CSRFToken"] = csrfToken(csrfCookie);
    }
    if (options.ifMatch !== undefined) {
      headers["If-Match"] = `"${options.ifMatch}"`;
    }
    const target = address(post ? path : withQuery(path, input));
    const known = method === "GET" ? remembered.get(target) : undefined;
    if (known !== undefined) {
      headers["If-None-Match"] = known.etag;
    }
    let response: Response;
    try {
      response = await fetch(target, {
        method,
        headers,
        body: post ? JSON.stringify(input) : undefined,
        credentials: "same-origin",
        // The API never redirects; a redirect comes from a proxy in front that wants its own sign-in.
        redirect: "manual",
        signal: options.signal,
        keepalive: options.keepalive,
      });
    } catch (error) {
      if (!options.signal?.aborted) {
        reached("unreached", null);
      }
      throw error;
    }
    const requestId = response.headers.get("X-Request-Id");
    if (redirected(response)) {
      reached("reached", requestId);
      ended(EXPIRED);
      throw new ApiError(401, null);
    }
    reached(reach(response), requestId);
    if (response.status === 304 && known !== undefined) {
      return known.body as T;
    }
    if (!response.ok) {
      if (response.status === 401) {
        ended(response.headers.get(SIGNED_OUT_HEADER) ?? EXPIRED);
      }
      throw new ApiError(response.status, await errorReport(response), retryAfter(response));
    }
    const body = response.status === 204 ? undefined : await response.json();
    const etag = response.headers.get("ETag");
    if (method === "GET" && etag !== null) {
      remember(target, etag, body);
    }
    return body as T;
  }
  return { call };
}

/** How a call that got an answer ended. */
function reach(response: Response): Reach {
  if (UNREACHED.has(response.status)) {
    return "unreached";
  }
  if (response.status !== MAINTENANCE) {
    return "reached";
  }
  return response.headers.get("Content-Type")?.startsWith(PROBLEM) ? "recovering" : "maintenance";
}

/** A redirect the call did not follow: browsers hide it (`opaqueredirect`), other runtimes give the 3xx itself. */
function redirected(response: Response): boolean {
  const status = response.status;
  return response.type === "opaqueredirect" || (status >= 300 && status < 400 && status !== 304);
}

function remember(key: string, etag: string, body: unknown): void {
  remembered.delete(key);
  remembered.set(key, { etag, body });
  if (remembered.size > REMEMBERED) {
    const oldest = remembered.keys().next().value;
    if (oldest !== undefined) {
      remembered.delete(oldest);
    }
  }
}

function retryAfter(response: Response): number | null {
  const seconds = Number(response.headers.get("Retry-After") ?? Number.NaN);
  return Number.isFinite(seconds) ? seconds : null;
}

async function errorReport(response: Response): Promise<ErrorReport | null> {
  try {
    const body = (await response.json()) as { error?: ErrorReport };
    return body.error ?? null;
  } catch {
    return null;
  }
}
