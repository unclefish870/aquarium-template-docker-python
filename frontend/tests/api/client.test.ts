// The browser's API client (UI-08, UI-18): the generated calls over api/http.ts.
import { afterEach, describe, expect, it, vi } from "vitest";
import { delUser, dirJob, dirJobInput, keys, set, setRead, status } from "../../src/api/generated";
import { ApiError, csrfToken, withQuery } from "../../src/api/http";

type Recorded = { address: string; init: RequestInit };

function answer(status: number, body: unknown): { calls: Recorded[] } {
  const calls: Recorded[] = [];
  vi.stubGlobal("fetch", async (address: string, init: RequestInit) => {
    calls.push({ address, init });
    const text = body === undefined ? null : JSON.stringify(body);
    return new Response(text, { status, headers: { "Content-Type": "application/json" } });
  });
  return { calls };
}

function header(call: Recorded | undefined, name: string): string | undefined {
  return (call?.init.headers as Record<string, string> | undefined)?.[name];
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "aquarium_csrf=; max-age=0";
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
    document.cookie = "aquarium_csrf=token";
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
