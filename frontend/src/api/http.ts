// The one place that talks to the server (UI-08): the generated client (generated.ts) calls it for every
// endpoint of the API (UI-18). Changing calls carry the CSRF token, a versioned change its `If-Match`; an
// error answer becomes an `ApiError` with the server's `ErrorReport`.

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

  constructor(status: number, report: ErrorReport | null) {
    super(report?.message ?? `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.report = report;
  }
}

/** What a single call may add. */
export interface CallOptions {
  /** The version of the record the change was read at (`If-Match`). */
  ifMatch?: number;
  /** Ends the call early, for example when a view closes. */
  signal?: AbortSignal;
}

export type Method = "GET" | "POST" | "DELETE";
export type Values = Readonly<Record<string, string | number | boolean | null | undefined>>;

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
    const response = await fetch(post ? path : withQuery(path, input), {
      method,
      headers,
      body: post ? JSON.stringify(input) : undefined,
      credentials: "same-origin",
      redirect: "error",
      signal: options.signal,
    });
    if (!response.ok) {
      throw new ApiError(response.status, await errorReport(response));
    }
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  return { call };
}

async function errorReport(response: Response): Promise<ErrorReport | null> {
  try {
    const body = (await response.json()) as { error?: ErrorReport };
    return body.error ?? null;
  } catch {
    return null;
  }
}
