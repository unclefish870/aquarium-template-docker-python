// The audit log with access from outside (LOG-14, UI-18): the access beside its user, and the filter by it.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { AuditList } from "../../src/api/generated";
import { mountApp as mounted, unmountAll } from "../app/mount";
import { server } from "../server";

afterEach(unmountAll);

const AUDIT: AuditList = {
  schema_version: 1,
  entries: [
    {
      id: 1,
      at: "2026-11-03T18:00:00+00:00",
      actor: "ben",
      way: "api",
      command: "new_schedule",
      arguments: { name: "nightly" },
      exit_code: 0,
      error: null,
      access: "n8n",
      changes: [],
    },
  ],
  next: null,
};

describe("the audit log with access from outside", () => {
  it("names the access beside its user and filters by it", async () => {
    const asked: string[] = [];
    server.use(
      http.get("/api/v1/dir/audit", ({ request }) => {
        asked.push(new URL(request.url).search);
        return HttpResponse.json(AUDIT);
      }),
    );
    const { wrapper } = await mounted("/admin/audit");
    await flushPromises();
    await flushPromises();
    expect(wrapper.find(".list-group-item").text()).toContain("ben (n8n) · API");
    const access = wrapper.find(`input[id$="-access"]`);
    await access.setValue("n8n");
    await flushPromises();
    expect(asked.at(-1)).toBe("?limit=50&access=n8n");
  });
});
