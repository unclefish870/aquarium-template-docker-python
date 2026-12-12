// The page "Connections" (UI-20): the services with their state, setting one after the
// signed-in user's password with a plain warning without TLS, its secret on its own, checking and forgetting it; the
// webhooks with a new one whose secret the dialog shows once until the box, a test event, and deleting after the dry
// run.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ConnectionList, WebhookList, WebhookReport } from "../../src/api/generated";
import type { Connection, OfferedNeed, Webhook } from "../../src/connections/connections";
import { mountApp as mounted, shown, typeInto, unmountAll } from "../app/mount";
import { server } from "../server";

async function mountApp() {
  const app = await mounted("/admin/connections");
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

const HOME: Connection = {
  name: "home_assistant",
  need: "home_assistant",
  multiple: false,
  purpose: "switches the lights",
  auth_offered: ["bearer", "header"],
  set_up: true,
  base_url: "https://ha.lan/api/",
  auth: "bearer",
  header: null,
  secret: "stored",
  without_tls: false,
  timeout_seconds: 30,
  changed: "2026-11-15T08:00:00+00:00",
  kind: "http",
  host_key: null,
};
const DOCS: Connection = {
  ...HOME,
  name: "paperless",
  need: "paperless",
  purpose: "files the letters",
  set_up: false,
  base_url: null,
  auth: null,
  secret: "missing",
};
const STATION_NEED: OfferedNeed = {
  name: "weather",
  purpose: "fetches the weather reports",
  auth_offered: ["none", "bearer"],
};
const STATION_B: Connection = {
  name: "station_b",
  need: "weather",
  multiple: true,
  purpose: "fetches the weather reports",
  auth_offered: ["none", "bearer"],
  set_up: true,
  base_url: "https://feed.station-b.example/",
  auth: "none",
  header: null,
  secret: "none",
  without_tls: false,
  timeout_seconds: 30,
  changed: "2026-11-15T08:00:00+00:00",
  kind: "http",
  host_key: null,
};
const HOOK: Webhook = {
  name: "n8n",
  url: "https://n8n.lan/hook",
  events: ["backup_failed"],
  created: "2026-11-15T08:00:00+00:00",
  without_tls: false,
  waiting: 1,
  failed: 2,
  last_delivered: "2026-11-15T09:00:00+00:00",
};
const OFFERED = ["job_finished", "backup_failed"];

/** Answers the lists of the page and records nothing. */
function listing(
  connections: Connection[],
  webhooks: Webhook[] = [],
  needs: OfferedNeed[] = [],
  orphaned: string[] = [],
): void {
  const list: ConnectionList = {
    schema_version: 1,
    connections,
    next: null,
    offer: { needs, orphaned },
  };
  const hooks: WebhookList = {
    schema_version: 1,
    webhooks,
    next: null,
    offer: { events: OFFERED },
  };
  server.use(
    http.get("/api/v1/dir/connection", () => HttpResponse.json(list)),
    http.get("/api/v1/dir/webhook", () => HttpResponse.json(hooks)),
    http.post("/api/v1/confirmation", () => new HttpResponse(null, { status: 204 })),
  );
}

/** The confirmation of the app: its own password where the command asks for it, then its action. */
async function confirmWith(label: string, password = true): Promise<void> {
  if (password) {
    typeInto(await shown<HTMLInputElement>(".modal input[autocomplete=current-password]"), "mine");
  }
  (await shown<HTMLButtonElement>(".modal-footer button:not(:disabled)", label)).click();
  await flushPromises();
}

/** The dialog of a connection: the modal with the form of `ConnectionEdit`. */
const editDialog = () =>
  [...document.querySelectorAll(".modal")].find((modal) => modal.querySelector("form[novalidate]"));

const button = (wrapper: Awaited<ReturnType<typeof mountApp>>["wrapper"], text: string) =>
  wrapper.findAll("button").find((found) => found.text() === text);

describe("the services", () => {
  it("show where each is, how it signs in and how far it is", async () => {
    listing([HOME, DOCS]);
    const { wrapper } = await mountApp();
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows[0]).toContain("https://ha.lan/api/");
    expect(rows[0]).toContain("bearer token");
    expect(rows[0]).toContain("secret set in the app");
    expect(rows[0]).toContain("ready");
    expect(rows[1]).toContain("not set up");
  });

  it("name the connections of a need this version no longer offers, which only deleting removes", async () => {
    listing([HOME], [], [], ["station_b"]);
    const { wrapper } = await mountApp();
    expect(wrapper.find(".alert-warning").text()).toContain("never called: station_b");
  });

  it("say so when the program calls none, and when they cannot be read", async () => {
    listing([]);
    const empty = await mountApp();
    expect(empty.wrapper.text()).toContain("The program calls no services outside it.");
    unmountAll();
    server.use(
      http.get("/api/v1/dir/connection", () =>
        HttpResponse.json(
          { error: { message: "No.", exit_code: 1, error_id: null, argument: null } },
          { status: 500 },
        ),
      ),
    );
    const failed = await mountApp();
    await vi.waitFor(() => expect(failed.wrapper.find(".alert-danger").text()).toContain("No."));
  });

  it("are set after the signed-in user's password, with a warning without TLS and a header only for its way", async () => {
    listing([HOME]);
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/edit/connection", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ schema_version: 1, connection: HOME, changed: true });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Set")?.trigger("click");
    const url = await shown<HTMLInputElement>(".modal input[type=url]");
    expect(url.value).toBe("https://ha.lan/api/");
    typeInto(url, "http://192.168.1.20:8123/api/");
    await vi.waitFor(() => expect(editDialog()?.textContent).toContain("Without TLS"));
    const select = editDialog()?.querySelector("select") as HTMLSelectElement;
    select.value = "header";
    select.dispatchEvent(new Event("change"));
    await flushPromises();
    const header = editDialog()?.querySelectorAll<HTMLInputElement>("input[autocomplete=off]")[1];
    typeInto(header as HTMLInputElement, "X-Api-Key");
    await flushPromises();
    (editDialog()?.querySelector("form") as HTMLFormElement).requestSubmit();
    await confirmWith("Save");
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      name: "home_assistant",
      url: "http://192.168.1.20:8123/api/",
      auth: "header",
      header: "X-Api-Key",
      timeout: 30,
    });
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The connection home_assistant was set."),
    );
  });

  it("show the server's word on the address beside the field", async () => {
    listing([HOME]);
    server.use(
      http.post("/api/v1/edit/connection", () =>
        HttpResponse.json(
          { error: { message: "Not an address.", exit_code: 2, error_id: null, argument: "url" } },
          { status: 400 },
        ),
      ),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Set")?.trigger("click");
    await shown(".modal input[type=url]");
    (editDialog()?.querySelector("form") as HTMLFormElement).requestSubmit();
    await confirmWith("Save");
    await vi.waitFor(() =>
      expect(editDialog()?.querySelector(".invalid-feedback")?.textContent?.trim()).toBe(
        "Not an address.",
      ),
    );
  });

  it("of an SFTP server take its address with the user and its host key, and leave a private key to Docker", async () => {
    const scans: Connection = {
      ...HOME,
      name: "scans",
      need: "scans",
      purpose: "keeps the scans",
      auth_offered: ["password", "key"],
      base_url: "sftp://aquarium@nas.lan/scans",
      auth: "key",
      secret: "docker",
      kind: "sftp",
    };
    listing([scans]);
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/edit/connection", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ schema_version: 1, connection: scans, changed: true });
      }),
    );
    const { wrapper } = await mountApp();
    expect(wrapper.text()).toContain("host key missing");
    await button(wrapper, "Set")?.trigger("click");
    const url = await shown<HTMLInputElement>(".modal input[type=text]");
    expect(url.value).toBe("sftp://aquarium@nas.lan/scans");
    expect(editDialog()?.textContent).toContain(
      "/ alone is the server's root, nothing after the host the user's home.",
    );
    typeInto(
      editDialog()?.querySelector<HTMLInputElement>("input[spellcheck=false]") as HTMLInputElement,
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA",
    );
    await flushPromises();
    (editDialog()?.querySelector("form") as HTMLFormElement).requestSubmit();
    await confirmWith("Save");
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({
      name: "scans",
      url: "sftp://aquarium@nas.lan/scans",
      auth: "key",
      timeout: 30,
      host_key: "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA",
    });
    await vi.waitFor(() => expect(editDialog()).toBeUndefined());
    await button(wrapper, "Secret")?.trigger("click");
    await vi.waitFor(() =>
      expect(editDialog()?.textContent).toContain("only as the Docker secret connection_scans."),
    );
    expect(editDialog()?.querySelector("input[type=password]")).toBeNull();
    const buttons = [...(editDialog()?.querySelectorAll(".modal-footer button") ?? [])];
    expect(buttons.map((found) => found.textContent?.trim())).toEqual(["Close"]); // nothing to save
  });

  it("get their secret on its own, sent once and never shown", async () => {
    listing([HOME]);
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/edit/connection-secret", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ schema_version: 1, connection: HOME, changed: true });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Secret")?.trigger("click");
    typeInto(await shown<HTMLInputElement>(".modal input[autocomplete=off][type=password]"), "tok");
    (editDialog()?.querySelector("form") as HTMLFormElement).requestSubmit();
    await confirmWith("Save");
    await vi.waitFor(() => expect(sent).toEqual([{ name: "home_assistant", secret: "tok" }]));
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The secret of home_assistant was set."),
    );
  });

  it("are checked now, and a failed check is said", async () => {
    listing([HOME]);
    let calls = 0;
    server.use(
      http.get("/api/v1/type/connection", () => {
        calls += 1;
        if (calls > 1) {
          return HttpResponse.json(
            { error: { message: "Down.", exit_code: 4, error_id: null, argument: null } },
            { status: 503 },
          );
        }
        return HttpResponse.json({
          schema_version: 1,
          connection: HOME,
          reachable: true,
          status: 200,
          ms: 12,
          error: null,
        });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Check")?.trigger("click");
    await vi.waitFor(() => expect(wrapper.find("tbody").text()).toContain("answers in 12 ms"));
    await button(wrapper, "Check")?.trigger("click");
    await vi.waitFor(() => expect(document.body.textContent).toContain("Down."));
  });

  it("are forgotten after the dry run and the signed-in user's password", async () => {
    listing([HOME]);
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/connection", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({ schema_version: 1, connection: HOME, changed: true });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Forget")?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain(
        "The connection home_assistant would be forgotten.",
      ),
    );
    await confirmWith("Forget");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual([
      "?name=home_assistant&dry_run=true",
      "?name=home_assistant&confirm=true",
    ]);
  });

  it("create and delete named connections for a multiple need", async () => {
    listing([], [], [STATION_NEED]);
    const created: unknown[] = [];
    const deleted: string[] = [];
    server.use(
      http.post("/api/v1/new/connection", async ({ request }) => {
        created.push(await request.json());
        return HttpResponse.json({ schema_version: 1, connection: STATION_B, changed: true });
      }),
      http.delete("/api/v1/del/connection", ({ request }) => {
        deleted.push(new URL(request.url).search);
        return HttpResponse.json({ schema_version: 1, connection: STATION_B, changed: true });
      }),
    );
    const { wrapper } = await mountApp();
    expect(wrapper.text()).toContain("No connections are set up yet.");
    await button(wrapper, "New connection")?.trigger("click");
    const nameInput = await shown<HTMLInputElement>(
      ".modal input[autocomplete=off]:not([type=url])",
    );
    typeInto(nameInput, "station_b");
    const urlInput = await shown<HTMLInputElement>(".modal input[type=url]");
    typeInto(urlInput, "https://feed.station-b.example/");
    (editDialog()?.querySelector("form") as HTMLFormElement).requestSubmit();
    await confirmWith("Create");
    await vi.waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toEqual({
      name: "station_b",
      need: "weather",
      url: "https://feed.station-b.example/",
      auth: "none",
      timeout: 30,
    });
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The connection station_b was created."),
    );

    unmountAll();
    listing([STATION_B], [], [STATION_NEED]);
    const withInstance = await mountApp();
    expect(withInstance.wrapper.find("tbody").text()).toContain("station_b");
    await button(withInstance.wrapper, "Delete")?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The connection station_b would be deleted."),
    );
    await confirmWith("Delete");
    await vi.waitFor(() =>
      expect(deleted).toEqual(["?name=station_b&dry_run=true", "?name=station_b&confirm=true"]),
    );
  });
});

describe("the webhooks", () => {
  it("show their address, events and deliveries", async () => {
    listing([], [HOOK]);
    const { wrapper } = await mountApp();
    const row = wrapper.findAll("tbody tr").at(-1)?.text() ?? "";
    expect(row).toContain("https://n8n.lan/hook");
    expect(row).toContain("2 failed");
    expect(row).toContain("1 waiting");
  });

  it("are created after the signed-in user's password, and the dialog shows the secret once until the box", async () => {
    listing([]);
    const sent: unknown[] = [];
    const created: WebhookReport = {
      schema_version: 1,
      webhook: HOOK,
      changed: true,
      secret: "whsec_abc",
      delivery: null,
    };
    server.use(
      http.post("/api/v1/new/webhook", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(created);
      }),
    );
    const { wrapper } = await mountApp();
    expect(wrapper.text()).toContain("There are no webhooks.");
    await button(wrapper, "New webhook")?.trigger("click");
    const form = wrapper.find("form.card-body");
    const fields = form.findAll("input[autocomplete=off]");
    await fields[0]?.setValue(" n8n ");
    await fields[1]?.setValue("https://n8n.lan/hook");
    await form.find("input[type=checkbox][value=backup_failed]").setValue(true);
    await form.trigger("submit");
    await confirmWith("Create");
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({ name: "n8n", url: "https://n8n.lan/hook", events: "backup_failed" });
    const secret = await shown<HTMLInputElement>(".modal input[readonly]");
    expect(secret.value).toBe("whsec_abc");
    const dialog = secret.closest(".modal") as Element;
    const close = dialog.querySelector<HTMLButtonElement>(
      ".modal-footer button",
    ) as HTMLButtonElement;
    expect(close.disabled).toBe(true);
    dialog.querySelector<HTMLInputElement>("input[type=checkbox]")?.click();
    await vi.waitFor(() => expect(close.disabled).toBe(false));
    close.click();
    await vi.waitFor(() => expect(document.querySelector(".modal input[readonly]")).toBeNull());
  });

  it("send a test event at once, and say what failed", async () => {
    listing([], [HOOK]);
    let calls = 0;
    server.use(
      http.post("/api/v1/run/webhook", () => {
        calls += 1;
        return calls > 1
          ? HttpResponse.json(
              { error: { message: "Gone.", exit_code: 5, error_id: null, argument: null } },
              { status: 404 },
            )
          : HttpResponse.json({
              schema_version: 1,
              webhook: HOOK,
              changed: true,
              secret: null,
              delivery: "msg_1",
            });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Test")?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("A test event was sent to n8n."),
    );
    await button(wrapper, "Test")?.trigger("click");
    await vi.waitFor(() => expect(document.body.textContent).toContain("Gone."));
  });

  it("are deleted after the dry run, without the password", async () => {
    listing([], [HOOK]);
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/webhook", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({
          schema_version: 1,
          webhook: HOOK,
          changed: true,
          secret: null,
          delivery: null,
        });
      }),
    );
    const { wrapper } = await mountApp();
    await button(wrapper, "Delete")?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The webhook n8n would be deleted."),
    );
    await confirmWith("Delete", false);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual(["?name=n8n&dry_run=true", "?name=n8n&confirm=true"]);
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The webhook n8n was deleted."),
    );
  });
});
