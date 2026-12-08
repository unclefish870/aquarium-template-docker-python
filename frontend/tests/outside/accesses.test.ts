// The accesses from outside in the app (UI-18, SEC-09, block external-access): the profile page with the
// list, a new access after the signed-in user's password and its token once in a dialog that closes only after the box;
// revoking with the dry run; the administration's page of every user with the user filter and without creating; the
// warning of what stays closed from outside, beside the form and on the roles page.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AccessList, AccessReport } from "../../src/api/generated";
import {
  type Access,
  dayOf,
  emptyForm,
  newAccessInput,
  type Offer,
  originHost,
  strongRole,
} from "../../src/outside/accesses";
import { enabled, mountApp as mounted, shown, typeInto, unmountAll } from "../app/mount";
import { answers, MEMBER, server } from "../server";

async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

const OFFER: Offer = {
  roles: [
    { name: "read", admin_level: false },
    { name: "operate", admin_level: false },
    { name: "maintenance", admin_level: true },
  ],
  days: 90,
};

const TOKEN: Access = {
  name: "backup-script",
  user: "ada",
  kind: "token",
  role: "operate",
  created: "2026-11-01T10:00:00+00:00",
  expires: "2027-01-30T10:00:00+00:00",
  last_used: null,
  expired: false,
  origin: null,
};
const CLIENT: Access = { ...TOKEN, name: "n8n", kind: "client", role: "read", expires: null };
const OLD: Access = {
  ...TOKEN,
  name: "old-phone",
  user: "ben",
  expires: "2026-10-01T10:00:00+00:00",
  expired: true,
};

const listed = (accesses: Access[]): AccessList => ({
  schema_version: 1,
  accesses,
  next: null,
  offer: OFFER,
});

/** Answers `dir access` with the accesses and records the query of each call. */
function listing(accesses: Access[]): string[] {
  const asked: string[] = [];
  server.use(
    http.get("/api/v1/dir/access", ({ request }) => {
      asked.push(new URL(request.url).search);
      return HttpResponse.json(listed(accesses));
    }),
  );
  return asked;
}

/** Answers the confirmation of the signed-in user's password. */
function confirming(): void {
  server.use(http.post("/api/v1/confirmation", () => new HttpResponse(null, { status: 204 })));
}

async function confirmWith(label: string): Promise<void> {
  typeInto(await shown<HTMLInputElement>(".modal input[type=password]"), "mine");
  (await enabled(".modal button", label)).click();
  await flushPromises();
}

/** The dialog that shows a new access's values. */
const secretDialog = () =>
  [...document.querySelectorAll(".modal")].find((modal) => modal.querySelector("input[readonly]"));

const button = (wrapper: Awaited<ReturnType<typeof mountApp>>["wrapper"], text: string) =>
  wrapper.findAll("button").find((found) => found.text() === text);

describe("the form's values", () => {
  it("start with a token, the first role offered and 90 days", () => {
    expect(emptyForm(OFFER)).toEqual({ name: "", kind: "token", role: "read", expiry: 90 });
    expect(emptyForm(undefined)).toEqual({ name: "", kind: "token", role: "", expiry: 90 });
  });

  it("send days or never, and the name without spaces around it", () => {
    expect(newAccessInput({ name: " ci ", kind: "token", role: "read", expiry: 365 })).toEqual({
      name: "ci",
      kind: "token",
      role: "read",
      days: 365,
    });
    expect(
      newAccessInput({ name: "n8n", kind: "client", role: "operate", expiry: "never" }),
    ).toEqual({
      name: "n8n",
      kind: "client",
      role: "operate",
      never: true,
    });
  });

  it("know a role with commands of the level admin", () => {
    expect(strongRole(OFFER, "maintenance")).toBe(true);
    expect(strongRole(OFFER, "operate")).toBe(false);
    expect(strongRole(undefined, "maintenance")).toBe(false);
  });

  it("show the day in the language, without the time", () => {
    expect(dayOf("en", "2026-11-01T10:00:00+00:00")).toBe("Nov 1, 2026");
    expect(dayOf("de", "2026-11-01T10:00:00+00:00")).toBe("01.11.2026");
  });

  it("name an MCP connection's origin by its host, the address itself if it has none", () => {
    expect(originHost("https://claude.ai/oauth/mcp-oauth-client-metadata")).toBe("claude.ai");
    expect(originHost("https://agent.example:8443/meta.json")).toBe("agent.example:8443");
    expect(originHost("not an address")).toBe("not an address");
  });
});

describe("the signed-in user's accesses", () => {
  it("are reached from the profile and lead back to it", async () => {
    listing([]);
    const { wrapper, router } = await mountApp("/account");
    const link = wrapper.find("a[href='/app/account/accesses']");
    expect(link.text()).toBe("Manage accesses");
    await link.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("accesses");
    expect(wrapper.find(".page-header a[href='/app/account']").text()).toBe("Back to my profile");
  });

  it("list only one's own, with never and expired plain", async () => {
    const asked = listing([TOKEN, CLIENT, { ...OLD, user: "ada" }]);
    const { wrapper } = await mountApp("/account/accesses");
    expect(asked[0]).toContain("user=ada");
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows).toHaveLength(3);
    expect(rows[0]).toContain("never used");
    expect(rows[1]).toContain("OAuth client");
    expect(wrapper.findAll("tbody tr")[1]?.find(".badge").text()).toBe("never expires");
    const expired = wrapper.findAll("tbody tr")[2];
    expect(expired?.find(".badge.bg-danger-lt").text()).toBe("expired");
    expect(expired?.find("time[datetime='2026-10-01T10:00:00+00:00']").text()).toBe("Oct 1, 2026");
    expect(wrapper.find("thead").text()).not.toContain("User");
  });

  it("are made after the signed-in user's password, and the dialog shows the client once until the box", async () => {
    listing([]);
    confirming();
    const sent: unknown[] = [];
    const created: AccessReport = {
      schema_version: 1,
      access: CLIENT,
      changed: true,
      token: null,
      client_id: "the-client-id",
      secret: "the-secret",
    };
    server.use(
      http.post("/api/v1/new/access", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(created);
      }),
    );
    const { wrapper } = await mountApp("/account/accesses");
    await button(wrapper, "New access")?.trigger("click");
    const form = wrapper.find("form.card");
    await form.find("input[autocomplete=off]").setValue("n8n");
    await form.find("input[type=radio][value=client]").setValue(true);
    const selects = form.findAll("select");
    expect(selects[1]?.findAll("option").map((option) => option.text())).toEqual([
      "after 30 days",
      "after 90 days",
      "after 365 days",
      "never",
    ]);
    expect((selects[1]?.element as HTMLSelectElement).selectedIndex).toBe(1);
    await selects[1]?.setValue(selects[1]?.findAll("option")[3]?.element.value);
    await form.trigger("submit");
    await confirmWith("Create the access");
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({ name: "n8n", kind: "client", role: "read", never: true });
    await vi.waitFor(() => expect(secretDialog()?.textContent).toContain("never again"));
    const dialog = secretDialog() as Element;
    const values = [...dialog.querySelectorAll<HTMLInputElement>("input[readonly]")].map(
      (v) => v.value,
    );
    expect(values).toEqual(["the-client-id", "the-secret", `${window.location.origin}/o/token/`]);
    expect(dialog.querySelector(".btn-close")).toBeNull();
    const close = [...dialog.querySelectorAll<HTMLButtonElement>(".modal-footer button")];
    expect(close.map((one) => [one.textContent?.trim(), one.disabled])).toEqual([["Close", true]]);
    dialog.querySelector<HTMLInputElement>("input[type=checkbox]")?.click();
    await vi.waitFor(() => expect(close[0]?.disabled).toBe(false));
    close[0]?.click();
    await vi.waitFor(() => expect(secretDialog()).toBeUndefined());
  });

  it("copy a value, or select it where the browser keeps the clipboard closed", async () => {
    listing([]);
    confirming();
    server.use(
      http.post("/api/v1/new/access", () =>
        HttpResponse.json({
          schema_version: 1,
          access: TOKEN,
          changed: true,
          token: "tok-1",
          client_id: null,
          secret: null,
        }),
      ),
    );
    const writeText = vi
      .fn()
      .mockRejectedValueOnce(new Error("not allowed"))
      .mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { wrapper } = await mountApp("/account/accesses");
    await button(wrapper, "New access")?.trigger("click");
    await wrapper.find("form.card input[autocomplete=off]").setValue("backup-script");
    await wrapper.find("form.card").trigger("submit");
    await confirmWith("Create the access");
    (await enabled(".modal button", "Copy")).click();
    await vi.waitFor(() =>
      expect(document.querySelector(".modal .form-text")?.textContent).toContain("Selected"),
    );
    (await enabled(".modal button", "Copy")).click();
    await vi.waitFor(() =>
      expect(document.querySelector(".modal .form-text")?.textContent?.trim()).toBe("Copied."),
    );
    expect(writeText).toHaveBeenCalledWith("tok-1");
  });

  it("say what stays closed from outside, plainly a warning for a role with admin commands", async () => {
    listing([]);
    const { wrapper } = await mountApp("/account/accesses");
    await button(wrapper, "New access")?.trigger("click");
    const notice = () => wrapper.find("form.card .alert");
    expect(notice().classes()).toContain("alert-info");
    expect(notice().text()).toContain("never manages users, roles or accesses");
    await wrapper.find("form.card select").setValue("maintenance");
    expect(notice().classes()).toContain("alert-warning");
    expect(notice().text()).toContain("commands of the level admin");
  });

  it("show the server's word on a name beside the field", async () => {
    listing([]);
    confirming();
    server.use(
      http.post("/api/v1/new/access", () =>
        HttpResponse.json(
          {
            error: {
              message: "ada has an access ci already.",
              exit_code: 4,
              error_id: null,
              argument: "name",
            },
          },
          { status: 422 },
        ),
      ),
    );
    const { wrapper } = await mountApp("/account/accesses");
    await button(wrapper, "New access")?.trigger("click");
    await wrapper.find("form.card input[autocomplete=off]").setValue("ci");
    await wrapper.find("form.card").trigger("submit");
    await confirmWith("Create the access");
    await vi.waitFor(() =>
      expect(wrapper.find(".invalid-feedback").text()).toBe("ada has an access ci already."),
    );
    expect(document.querySelector(".modal input[readonly]")).toBeNull();
  });

  it("are revoked after the dry run and the signed-in user's password, without naming the user", async () => {
    listing([TOKEN]);
    confirming();
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/access", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({
          schema_version: 1,
          access: TOKEN,
          changed: true,
          token: null,
          client_id: null,
          secret: null,
        });
      }),
    );
    const { wrapper } = await mountApp("/account/accesses");
    await button(wrapper, "Revoke")?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain(
        "The access backup-script of ada would be revoked.",
      ),
    );
    await confirmWith("Revoke");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual(["?name=backup-script&dry_run=true", "?name=backup-script&confirm=true"]);
  });

  it("are open to every user, the administration's page only to administrators", async () => {
    server.use(answers.session(MEMBER));
    listing([]);
    const own = await mountApp("/account/accesses");
    expect(own.router.currentRoute.value.name).toBe("accesses");
    unmountAll();
    const all = await mountApp("/admin/accesses");
    expect(all.router.currentRoute.value.name).toBe("status");
  });
});

describe("the accesses of every user", () => {
  it("show the user, filter by one and revoke the access of whoever it belongs to", async () => {
    const asked = listing([TOKEN, OLD]);
    confirming();
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/access", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({
          schema_version: 1,
          access: OLD,
          changed: true,
          token: null,
          client_id: null,
          secret: null,
        });
      }),
    );
    const { wrapper } = await mountApp("/admin/accesses");
    expect(asked[0]).not.toContain("user=");
    expect(wrapper.find("thead").text()).toContain("User");
    expect(button(wrapper, "New access")).toBeUndefined();
    expect(wrapper.find(".page-header a[href='/app/admin']").exists()).toBe(true);
    await wrapper.find("main form.row input").setValue("ben");
    await wrapper.find("main form.row input").trigger("change");
    await flushPromises();
    expect(asked.at(-1)).toContain("user=ben");
    await wrapper
      .findAll("tbody tr")[1]
      ?.findAll("button")
      .find((b) => b.text() === "Revoke")
      ?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The access old-phone of ben would be revoked."),
    );
    await confirmWith("Revoke");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual([
      "?name=old-phone&user=ben&dry_run=true",
      "?name=old-phone&user=ben&confirm=true",
    ]);
  });
});

describe("the roles page", () => {
  it("warns once a custom role gets a command of the level admin", async () => {
    server.use(
      http.get("/api/v1/type/role", () =>
        HttpResponse.json({
          schema_version: 1,
          name: "auditor",
          fixed: false,
          commands: ["dir_audit"],
          accounts: 0,
        }),
      ),
    );
    const { wrapper } = await mountApp("/admin/roles");
    await wrapper
      .findAll("tbody tr")[3]
      ?.findAll("button")
      .find((b) => b.text() === "Commands")
      ?.trigger("click");
    await flushPromises();
    expect(wrapper.find("form.card .alert-warning").text()).toContain(
      "commands of the level admin",
    );
    const audit = wrapper
      .findAll("form.card input[type=checkbox]")
      .find((box) => (box.element as HTMLInputElement).checked);
    await audit?.setValue(false);
    expect(wrapper.find("form.card .alert-warning").exists()).toBe(false);
  });
});
