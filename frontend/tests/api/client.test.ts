// The browser's API client (UI-08, UI-18): the generated calls over api/http.ts.
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CSRF_COOKIE,
  delUser,
  dirJob,
  dirJobInput,
  keys,
  set,
  setRead,
  status,
} from "../../src/api/generated";
import {
  ApiError,
  csrfToken,
  onReached,
  onSignedOut,
  type Reach,
  signingOut,
  withQuery,
} from "../../src/api/http";

type Recorded = { address: string; init: RequestInit };

function answer(
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
): { calls: Recorded[] } {
  const calls: Recorded[] = [];
  vi.stubGlobal("fetch", async (address: string, init: RequestInit) => {
    calls.push({ address, init });
    const text = body === undefined || status === 304 ? null : JSON.stringify(body);
    return new Response(text, {
      status,
      headers: { "Content-Type": "application/json", ...headers },
    });
  });
  return { calls };
}

function header(call: Recorded | undefined, name: string): string | undefined {
  return (call?.init.headers as Record<string, string> | undefined)?.[name];
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = `${CSRF_COOKIE}=; max-age=0`;
  onSignedOut(() => undefined);
  onReached(() => undefined);
});

describe("http", () => {
  it("reads the CSRF token from its cookie", () => {
    expect(csrfToken("p_csrf", "a=1; p_csrf=abc%3D; b=2")).toBe("abc=");
    expect(csrfToken("p_csrf", "a=1")).toBe("");
  });

  it("puts only given arguments in the query", () => {
    expect(withQuery("/x", { a: 1, b: true, c: undefined, d: null })).toBe("/x?a=1&b=true");
    expect(withQuery("/x", {})).toBe("/x");
  });
});

describe("generated calls", () => {
  it("read with GET and the arguments in the query, without the CSRF token", async () => {
    const { calls } = answer(200, { schema_version: 1, jobs: [], next: null });
    const list = await dirJob({ limit: 5, reverse: true });
    expect(list.next).toBeNull();
    expect(calls[0]?.address).toBe("/api/v1/dir/job?limit=5&reverse=true");
    expect(calls[0]?.init.method).toBe("GET");
    expect(header(calls[0], "X-CSRFToken")).toBeUndefined();
  });

  it("change with POST, a JSON body, the CSRF token and If-Match", async () => {
    document.cookie = `${CSRF_COOKIE}=token`;
    const { calls } = answer(200, { schema_version: 1, entries: [], changed: true, version: 4 });
    await set({ key: "log.level", value: "debug" }, { ifMatch: 3 });
    expect(calls[0]?.address).toBe("/api/v1/set");
    expect(calls[0]?.init.body).toBe('{"key":"log.level","value":"debug"}');
    expect(header(calls[0], "X-CSRFToken")).toBe("token");
    expect(header(calls[0], "If-Match")).toBe('"3"');
  });

  it("delete with DELETE and the arguments in the query", async () => {
    const { calls } = answer(200, { schema_version: 1 });
    await delUser({ name: "ben", dry_run: true });
    expect(calls[0]?.address).toBe("/api/v1/del/user?name=ben&dry_run=true");
    expect(calls[0]?.init.method).toBe("DELETE");
  });

  it("turn an error answer into an ApiError with the server's report", async () => {
    const report = { message: "no", exit_code: 2, error_id: null, argument: "limit" };
    answer(400, { schema_version: 1, error: report });
    const failure = await status().catch((error: unknown) => error);
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).status).toBe(400);
    expect((failure as ApiError).report).toEqual(report);
  });

  it("check their input as the server does", () => {
    expect(dirJobInput.safeParse({ limit: 1001 }).success).toBe(false);
    expect(dirJobInput.safeParse({ status: "asleep" }).success).toBe(false);
    expect(dirJobInput.safeParse({ status: "failed", limit: 10 }).success).toBe(true);
  });

  it("have query keys with their input", async () => {
    expect(keys.dirJob({ limit: 5 })).toEqual(["api", "dir_job", { limit: 5 }]);
    expect(keys.status()).toEqual(["api", "status"]);
    const { calls } = answer(200, { schema_version: 1, entries: [], changed: false, version: 0 });
    await setRead({ key: "log.level" });
    expect(calls[0]?.address).toBe("/api/v1/set?key=log.level");
  });
});

describe("answers", () => {
  it("of a reading address come again from memory on 304, the same object", async () => {
    const list = { schema_version: 1, jobs: [], next: null };
    const { calls } = answer(200, list, { ETag: 'W/"1"' });
    const first = await dirJob();
    answer(304, undefined, { ETag: 'W/"1"' });
    const again = await dirJob();
    expect(again).toBe(first);
    expect(header(calls[0], "If-None-Match")).toBeUndefined();
  });

  it("send the ETag of the last answer of the same address only", async () => {
    answer(200, { schema_version: 1, jobs: [], next: null }, { ETag: 'W/"1"' });
    await dirJob();
    const { calls } = answer(200, { schema_version: 1, jobs: [], next: null });
    await dirJob();
    await dirJob({ limit: 5 });
    expect(header(calls[0], "If-None-Match")).toBe('W/"1"');
    expect(header(calls[1], "If-None-Match")).toBeUndefined();
  });

  it("401 ends the session: the handler gets the reason, the call still fails", async () => {
    const signedOut = vi.fn();
    onSignedOut(signedOut);
    const body = {
      schema_version: 1,
      error: { message: "no", exit_code: 2, error_id: null, argument: null },
    };
    answer(401, body, { "X-Aquarium-Signed-Out": "removed" });
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    expect(signedOut).toHaveBeenCalledExactlyOnceWith("removed");
    answer(401, body);
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    expect(signedOut).toHaveBeenLastCalledWith("expired");
  });

  it("401 while this tab signs out itself leaves the way to the sign-out's page; the call still fails", async () => {
    const signedOut = vi.fn();
    onSignedOut(signedOut);
    signingOut();
    const body = {
      schema_version: 1,
      error: { message: "no", exit_code: 2, error_id: null, argument: null },
    };
    answer(401, body);
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    answer(302, undefined, { Location: "https://proxy.example/sign-in" });
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    expect(signedOut).not.toHaveBeenCalled();
    onSignedOut(signedOut);
    answer(401, body);
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    expect(signedOut).toHaveBeenCalledExactlyOnceWith("expired");
  });

  it("a redirect from a proxy in front goes to the sign-in; the program was reached", async () => {
    const signedOut = vi.fn();
    const reached: Reach[] = [];
    onSignedOut(signedOut);
    onReached((how) => reached.push(how));
    const { calls } = answer(302, undefined, { Location: "https://proxy.example/sign-in" });
    await expect(status()).rejects.toBeInstanceOf(ApiError);
    expect(calls[0]?.init.redirect).toBe("manual");
    expect(signedOut).toHaveBeenCalledExactlyOnceWith("expired");
    expect(reached).toEqual(["reached"]);
  });

  it("tell whether they reached the program, found it restoring a backup, or not got there", async () => {
    const reached: Reach[] = [];
    onReached((how) => reached.push(how));
    const report = { message: "restore", exit_code: 7, error_id: null, argument: null };
    for (const code of [200, 503, 502, 504]) {
      answer(code, code === 200 ? {} : { schema_version: 1, error: report });
      await status().catch(() => undefined);
    }
    vi.stubGlobal("fetch", async () => {
      throw new TypeError("network");
    });
    await status().catch(() => undefined);
    expect(reached).toEqual(["reached", "maintenance", "unreached", "unreached", "unreached"]);
  });

  it("tell the steward's own 503 apart: the program recovers, with the request ID", async () => {
    const reached: [Reach, string | null][] = [];
    onReached((how, requestId) => reached.push([how, requestId]));
    const problem = {
      type: "urn:aquarium:recovering",
      status: 503,
      request_id: "00000000000000ab",
    };
    answer(503, problem, {
      "Content-Type": "application/problem+json",
      "X-Request-Id": "00000000000000ab",
      "Retry-After": "5",
    });
    const failure = (await status().catch((error: unknown) => error)) as ApiError;
    expect(reached).toEqual([["recovering", "00000000000000ab"]]);
    expect([failure.status, failure.retryAfter, failure.report]).toEqual([503, 5, null]);
  });

  it("429 says when to try again", async () => {
    const report = { message: "later", exit_code: 2, error_id: null, argument: null };
    answer(429, { schema_version: 1, error: report }, { "Retry-After": "30" });
    const failure = (await status().catch((error: unknown) => error)) as ApiError;
    expect(failure.retryAfter).toBe(30);
  });
});
