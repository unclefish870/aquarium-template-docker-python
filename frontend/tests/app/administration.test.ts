// The administration (UI-05, LOG-13, LOG-14, SEC-09): its tiles, the users with their commands through the API
// as the CLI would call them, the audit log with its filters and changes, the metrics with the web vitals.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { About, AccountList, AuditList, MetricList } from "../../src/api/generated";
import { long } from "../../src/app/audit";
import { vitals } from "../../src/app/metrics";
import { ACCOUNTS, answers, MEMBER, STATUS, server } from "../server";
import { enabled, fill, mountApp as mounted, unmountAll } from "./mount";

async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

const button = (wrapper: Awaited<ReturnType<typeof mountApp>>["wrapper"], text: string) =>
  wrapper.findAll("button").find((found) => found.text() === text);

/** Answers the confirmation of the signed-in user's password, and records the passwords sent. */
function confirming(): string[] {
  const sent: string[] = [];
  server.use(
    http.post("/api/v1/confirmation", async ({ request }) => {
      sent.push(((await request.json()) as { password: string }).password);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return sent;
}

/** Types the signed-in user's password into the dialog once it is open and confirms with `label`. */
async function confirmWith(label: string): Promise<void> {
  await fill(".modal input[type=password]", "mine");
  (await enabled(".modal button", label)).click();
  await flushPromises();
}

describe("the administration", () => {
  it("leads with a tile to each of its views", async () => {
    const { wrapper } = await mountApp("/admin");
    const tiles = wrapper.findAll("a.card").map((tile) => tile.attributes("href"));
    const expected = ["users", "roles", "audit", "events", "metrics"];
    expected.push("accesses", "api"); // aquarium:block external-access
    expected.push("connections");
    expect(tiles).toEqual(expected.map((name) => `/app/admin/${name}`));
  });

  it("opens to an account only the views its role grants", async () => {
    server.use(answers.session(MEMBER));
    for (const path of ["/admin/users", "/admin/roles", "/admin/audit", "/admin/metrics"]) {
      const { router } = await mountApp(path);
      expect(router.currentRoute.value.name).toBe("status");
      unmountAll();
    }
    const empty = await mountApp("/admin");
    expect(empty.wrapper.findAll("a.card")).toHaveLength(0);
    unmountAll();
    const auditor = { ...MEMBER.account, role: "auditor", commands: ["dir_audit"] };
    server.use(answers.session({ ...MEMBER, account: auditor }));
    const own = await mountApp("/admin");
    const tiles = own.wrapper.findAll("a.card").map((tile) => tile.attributes("href"));
    expect(tiles).toEqual(["/app/admin/audit"]);
    unmountAll();
    server.use(
      http.get("/api/v1/dir/audit", () =>
        HttpResponse.json({ schema_version: 1, entries: [], next: null }),
      ),
    );
    const { router } = await mountApp("/admin/audit");
    expect(router.currentRoute.value.name).toBe("audit");
  });
});

describe("the users", () => {
  const listed: AccountList = {
    ...ACCOUNTS,
    accounts: [
      ...ACCOUNTS.accounts,
      {
        name: "cara",
        role: "auditor",
        two_factor: true,
        joined: "2026-10-03T10:00:00+00:00",
        last_login: null,
      },
    ],
  };
  const report = (name: string) => ({
    schema_version: 1,
    name,
    role: "operate",
    changed: true,
    signed_out: 0,
    cleanups_due: [],
  });

  it("are listed with their role, second factor and last sign-in", async () => {
    server.use(answers.accounts(listed));
    const { wrapper } = await mountApp("/admin/users");
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows[0]).toContain("ada");
    expect(rows[0]).toContain("(you)");
    expect(rows[0]).toContain("admin");
    expect(rows[1]).toContain("operate");
    expect(rows[2]).toContain("auditor");
    expect(rows[2]).toContain("two-factor");
    expect(rows[2]).toContain("never");
  });

  it("get a new one after the signed-in user's password, with the strength of its password", async () => {
    const passwords = confirming();
    const made: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/new/user", async ({ request }) => {
        made.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(report("dora"));
      }),
    );
    const { wrapper } = await mountApp("/admin/users");
    await button(wrapper, "New user")?.trigger("click");
    await wrapper.find("form.card").trigger("submit");
    expect(wrapper.findAll(".invalid-feedback").map((f) => f.text())).toContain(
      "Please fill this in.",
    );
    const fields = wrapper.findAll("form.card input");
    await fields[0]?.setValue("dora");
    await fields[1]?.setValue("a long passphrase");
    await fields[2]?.setValue("a long passphrase");
    await wrapper.find("form.card select").setValue("admin");
    await wrapper.find("form.card").trigger("submit");
    await flushPromises();
    await confirmWith("Create the user");
    await vi.waitFor(() => expect(made).toHaveLength(1));
    expect(passwords).toEqual(["mine"]);
    expect(made).toEqual([{ name: "dora", password: "a long passphrase", role: "admin" }]);
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The user dora was created."),
    );
  });

  it("refuse two passwords that differ before anything is sent", async () => {
    const asked = confirming();
    const { wrapper } = await mountApp("/admin/users");
    await button(wrapper, "Set password")?.trigger("click");
    const fields = wrapper.findAll("form.card input[type=password]");
    await fields[0]?.setValue("one passphrase");
    await fields[1]?.setValue("another one");
    await wrapper.find("form.card").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("The two new passwords differ.");
    expect(document.querySelector(".modal input[type=password]")).toBeNull();
    expect(asked).toEqual([]);
  });

  it("are deleted after the dry run and the signed-in user's password", async () => {
    confirming();
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/user", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({ ...report("ben"), cleanups_due: ["example.exclusions"] });
      }),
    );
    const { wrapper } = await mountApp("/admin/users");
    await wrapper
      .findAll("tbody tr")[1]
      ?.findAll("button")
      .find((b) => b.text() === "Delete")
      ?.trigger("click");
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("The user ben would be deleted."),
    );
    await confirmWith("Delete");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual(["?name=ben&dry_run=true", "?name=ben&confirm=true"]);
    // The cleanups run once the deletion committed; the message names them.
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain(
        "The user ben was deleted. Cleanup runs afterward: example.exclusions.",
      ),
    );
  });

  // aquarium:begin block two-factor
  it("lose a second factor only where they have one", async () => {
    confirming();
    server.use(answers.accounts(listed));
    const calls: string[] = [];
    server.use(
      http.delete("/api/v1/del/two-factor", ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({
          schema_version: 1,
          name: "cara",
          enabled: false,
          changed: true,
        });
      }),
    );
    const { wrapper } = await mountApp("/admin/users");
    const offers = wrapper
      .findAll("tbody tr")
      .map((row) => row.text().includes("Switch off two-factor"));
    expect(offers).toEqual([false, false, true]);
    await button(wrapper, "Switch off two-factor")?.trigger("click");
    await flushPromises();
    await confirmWith("Switch off two-factor");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls.at(-1)).toBe("?user=cara&confirm=true");
  });
  // aquarium:end block two-factor
});

describe("the roles", () => {
  /** Records the bodies of the calls of one changing command. */
  function recording(path: string, answer: object): Record<string, unknown>[] {
    const sent: Record<string, unknown>[] = [];
    server.use(
      http.post(path, async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ schema_version: 1, changed: true, ...answer });
      }),
    );
    return sent;
  }

  it("are listed, the fixed ones first, with what they grant and their accounts", async () => {
    const { wrapper } = await mountApp("/admin/roles");
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows.map((row) => row.split(" ")[0])).toEqual(["read", "operate", "admin", "auditor"]);
    expect(rows[0]).toContain("fixed");
    expect(rows[2]).toContain("every command");
    expect(rows[3]).toContain("1 command");
    expect(button(wrapper, "Rename")).toBeDefined();
  });

  it("get a new one like another after the signed-in user's password", async () => {
    confirming();
    const made = recording("/api/v1/new/role", {
      name: "viewer",
      fixed: false,
      commands: [],
      accounts: 0,
    });
    const { wrapper } = await mountApp("/admin/roles");
    await button(wrapper, "New role")?.trigger("click");
    await wrapper.find("form.card input").setValue("viewer");
    await wrapper.find("form.card select").setValue("read");
    await wrapper.find("form.card").trigger("submit");
    await flushPromises();
    await confirmWith("Create the role");
    await vi.waitFor(() => expect(made).toEqual([{ name: "viewer", like: "read" }]));
  });

  it("grant the commands ticked in their table, sent as allowed and denied", async () => {
    confirming();
    server.use(
      http.get("/api/v1/type/role", () =>
        HttpResponse.json({
          schema_version: 1,
          name: "auditor",
          fixed: false,
          commands: ["dir_audit"],
          accounts: 0,
          changed: false,
        }),
      ),
    );
    const changed = recording("/api/v1/edit/role", {
      name: "auditor",
      fixed: false,
      commands: ["dir_metric"],
      accounts: 0,
    });
    const { wrapper } = await mountApp("/admin/roles");
    const row = wrapper.findAll("tbody tr").find((found) => found.text().startsWith("auditor"));
    await row
      ?.findAll("button")
      .find((found) => found.text() === "Commands")
      ?.trigger("click");
    await flushPromises();
    const box = (command: string) =>
      wrapper
        .findAll("form.card tbody tr")
        .find((found) => found.find("code").text() === command)
        ?.find("input[type=checkbox]");
    expect((box("dir audit")?.element as HTMLInputElement).checked).toBe(true);
    expect(box("new user")).toBeUndefined(); // the management is never granted
    await box("dir audit")?.setValue(false);
    await box("dir metric")?.setValue(true);
    await wrapper.find("form.card").trigger("submit");
    await flushPromises();
    await confirmWith("Save");
    await vi.waitFor(() =>
      expect(changed).toEqual([{ name: "auditor", allow: "dir_metric", deny: "dir_audit" }]),
    );
  });

  it("show a fixed role's commands without letting them change", async () => {
    server.use(
      http.get("/api/v1/type/role", () =>
        HttpResponse.json({
          schema_version: 1,
          name: "read",
          fixed: true,
          commands: ["dir_job"],
          accounts: 0,
          changed: false,
        }),
      ),
    );
    const { wrapper } = await mountApp("/admin/roles");
    await wrapper
      .findAll("tbody tr")[0]
      ?.findAll("button")
      .find((found) => found.text() === "Show")
      ?.trigger("click");
    await flushPromises();
    const boxes = wrapper.findAll("form.card tbody input[type=checkbox]");
    expect(boxes.every((found) => (found.element as HTMLInputElement).disabled)).toBe(true);
    expect(boxes.filter((found) => (found.element as HTMLInputElement).checked)).toHaveLength(1);
    expect(button(wrapper, "Save")).toBeUndefined();
  });

  it("are given to an account after the signed-in user's password, never to the signed-in user's own account", async () => {
    confirming();
    const changed = recording("/api/v1/edit/user", {
      name: "ben",
      role: "auditor",
      signed_out: 0,
      cleanups_due: [],
    });
    const { wrapper } = await mountApp("/admin/users");
    const rows = wrapper.findAll("tbody tr");
    expect(rows[0]?.findAll("button").map((found) => found.text())).not.toContain("Change role");
    await rows[1]
      ?.findAll("button")
      .find((found) => found.text() === "Change role")
      ?.trigger("click");
    await wrapper.find("form.card select").setValue("auditor");
    await wrapper.find("form.card").trigger("submit");
    await flushPromises();
    await confirmWith("Change role");
    await vi.waitFor(() => expect(changed).toEqual([{ name: "ben", role: "auditor" }]));
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("ben has the role auditor now."),
    );
  });
});

describe("the audit log", () => {
  const AUDIT: AuditList = {
    schema_version: 1,
    entries: [
      {
        id: 2,
        at: "2026-11-03T18:05:00+00:00",
        actor: "ada",
        way: "web",
        command: "edit_schedule",
        arguments: { name: "nightly", when: "@hourly", dry_run: null },
        exit_code: 0,
        error: null,
        access: null,
        changes: [
          { subject: "schedule nightly when", before: "0 0 * * *", after: "0 * * * *" },
          {
            subject: "schedule nightly command",
            before: "backup",
            after: `clean ${"/data/x".repeat(8)}`,
          },
        ],
      },
      {
        id: 1,
        at: "2026-11-03T18:00:00+00:00",
        actor: null,
        way: "cli",
        command: "del_user",
        arguments: { name: "ben" },
        exit_code: 5,
        error: "account_unknown",
        access: null,
        changes: [],
      },
    ],
    next: null,
  };

  it("shows who did what, the result and each change, short ones word by word", async () => {
    server.use(http.get("/api/v1/dir/audit", () => HttpResponse.json(AUDIT)));
    const { wrapper } = await mountApp("/admin/audit");
    await vi.dynamicImportSettled(); // the diff view loads with the first long change
    await flushPromises();
    const items = wrapper.findAll(".list-group-item");
    expect(items[0]?.text()).toContain("edit schedule");
    expect(items[0]?.text()).toContain("ada · web interface");
    expect(items[0]?.find("code").text()).toBe("name=nightly when=@hourly");
    expect(items[0]?.findAll(".word-diff")).toHaveLength(1);
    expect(items[0]?.findAll(".diff-view")).toHaveLength(1);
    expect(items[1]?.text()).toContain("terminal · Nov 3, 2026");
    expect(items[1]?.text()).toContain("failed with 5 account_unknown");
  });

  it("asks the server with the filters", async () => {
    const asked: string[] = [];
    server.use(
      http.get("/api/v1/dir/audit", ({ request }) => {
        asked.push(new URL(request.url).search);
        return HttpResponse.json({ ...AUDIT, entries: [] });
      }),
    );
    const { wrapper } = await mountApp("/admin/audit");
    const [command, user] = wrapper.findAll("form.row input");
    await command?.setValue("del user");
    await user?.setValue("ada");
    await wrapper.find("form.row select").setValue("api");
    await flushPromises();
    expect(asked.at(-1)).toBe("?limit=50&command=del+user&user=ada&via=api");
    expect(wrapper.text()).toContain("The audit log is empty.");
  });

  it("takes the diff view for a long or multi-line value", () => {
    expect(long({ subject: "a", before: "x", after: "y" })).toBe(false);
    expect(long({ subject: "a", before: null, after: "x\ny" })).toBe(true);
    expect(long({ subject: "a", before: "x".repeat(61), after: null })).toBe(true);
  });
});

describe("the page About", () => {
  const ABOUT: About = {
    schema_version: 1,
    name: "aquarium",
    version: "1.2.3",
    python: "3.14.8",
    architecture: "aarch64",
    description: "A program.",
    repository: "",
    license: "MIT",
    aquarium: {
      version: "1.0.0",
      repository: "https://github.com/unclefish870/aquarium-template-docker-python",
      license: "MIT",
      copyright: "Copyright (c) 2026 Andreas Manz [unclefish870]",
      variant: "",
    },
    banner: "><>\n><(((o> built with Aquarium",
    components: [
      {
        name: "Aquarium template",
        version: "1.0.0",
        ecosystem: "aquarium",
        license: "MIT",
        inclusion: "project template (LIC-01)",
        kind: "template",
        part_of: "",
        source: "https://github.com/unclefish870/aquarium-template-docker-python",
        notice: "Copyright (c) 2026 Andreas Manz [unclefish870]",
        texts: [],
      },
      {
        name: "django",
        version: "6.1.3",
        ecosystem: "python",
        license: "BSD-3-Clause",
        inclusion: "Python runtime package",
        kind: "python",
        part_of: "",
        source: "https://www.djangoproject.com/",
        notice: "",
        texts: [],
      },
      {
        name: "echarts",
        version: "6.1.0",
        ecosystem: "npm",
        license: "Apache-2.0",
        inclusion: "bundled frontend package",
        kind: "npm",
        part_of: "",
        source: "https://echarts.apache.org/",
        notice: "Apache ECharts NOTICE",
        texts: [],
      },
    ],
    notice_texts: {},
  };
  const about = (body: About) =>
    server.use(
      answers.session(MEMBER), // every account
      http.get("/api/v1/about", () => HttpResponse.json(body)),
    );

  it("shows the system the program started on and its external programs, as the start recorded them", async () => {
    about(ABOUT);
    server.use(
      answers.status({
        ...STATUS,
        system: {
          architecture: "aarch64",
          cores: 3,
          cpu_quota: "250000 100000",
          memory_limit: 4_000_000_000,
          python: "3.14.8",
          django: "6.0",
          granian: "2.5",
          base_image: "debian:13-slim@sha256:a66b",
        },
        tools: [
          {
            name: "exiftool",
            path: "/opt/tools/exiftool/exiftool",
            state: "ok",
            version: "13.25",
            sha256: "ab12cd34",
            capabilities: ["jpeg", "png"],
          },
          {
            name: "ffmpeg",
            path: "/usr/bin/ffmpeg",
            state: "missing",
            version: null,
            sha256: null,
            capabilities: [],
          },
        ],
      }),
    );
    const { wrapper } = await mountApp("/about");
    const system = wrapper.find("#about-system-title").element.closest(".card")?.textContent;
    for (const fact of [
      "Django",
      "6.0",
      "Granian",
      "2.5",
      "3 cores (quota 2.5 cores)",
      "4,000 MB",
    ]) {
      expect(system).toContain(fact);
    }
    expect(system).toContain("debian:13-slim@sha256:a66b");
    const tools = wrapper.find("#about-tools-title").element.closest(".card");
    const rows = [...(tools?.querySelectorAll("li") ?? [])].map((row) => [
      row.querySelector("strong")?.textContent,
      row.querySelector(".badge")?.textContent?.trim(),
      ...[...row.querySelectorAll(".datagrid-item")].map((fact) =>
        [
          fact.querySelector("dt")?.textContent?.trim(),
          fact.querySelector("dd")?.textContent?.trim(),
        ].join(": "),
      ),
    ]);
    expect(rows).toEqual([
      [
        "exiftool",
        "ready",
        "Path: /opt/tools/exiftool/exiftool",
        "SHA-256: ab12cd34",
        "Can do: jpeg, png",
      ],
      ["ffmpeg", "missing", "Path: /usr/bin/ffmpeg"],
    ]);
    expect(tools?.querySelector("li")?.textContent).toContain("13.25");
    expect(tools?.querySelector(".badge.bg-danger-lt")?.textContent).toContain("missing");
  });

  it("leaves both out while nothing is recorded, and the tools when the program has none", async () => {
    about(ABOUT);
    server.use(answers.status({ ...STATUS, system: null }));
    const { wrapper } = await mountApp("/about");
    expect(wrapper.find("#about-system-title").exists()).toBe(false);
    expect(wrapper.find("#about-tools-title").exists()).toBe(false);
  });

  it("names the variant of the family the program is made from (REL-12)", async () => {
    about({ ...ABOUT, aquarium: { ...ABOUT.aquarium, variant: "reef" } });
    const { wrapper } = await mountApp("/about");
    expect(wrapper.find(".card-footer a").text()).toBe("Aquarium Reef");
    expect(wrapper.find(".datagrid").text()).toContain("Aquarium Reef");
  });

  it("heads with the banner for the eyes and names the program, its license and Aquarium", async () => {
    about(ABOUT);
    const { wrapper } = await mountApp("/about");
    const banner = wrapper.find(".about-banner");
    expect(banner.find("pre").attributes("aria-hidden")).toBe("true");
    expect(banner.find("pre").attributes("style")).toContain("6.173cqi");
    expect(wrapper.find("main h2").text()).toBe("aquarium");
    const text = wrapper.text();
    expect(text).toContain("MIT");
    expect(text).toContain("aarch64");
    expect(text).not.toContain("Repository"); // the program names none
    const link = wrapper.find(".card-footer a");
    expect([link.text(), link.attributes("href")]).toEqual([
      "Aquarium",
      "https://github.com/unclefish870/aquarium-template-docker-python",
    ]);
    expect(wrapper.find(".card-footer").text()).toContain("(MIT, Copyright (c) 2026 Andreas Manz");
  });

  it("shows and filters the shipped third-party components and their notices", async () => {
    about(ABOUT);
    const { wrapper } = await mountApp("/about");
    const card = wrapper.find("#about-components-title").element.closest(".card");
    expect(card?.textContent).toContain("3 of 3");
    expect(card?.textContent).toContain("django");
    expect(card?.textContent).toContain("Apache ECharts NOTICE");

    const searchInput = wrapper.find("input[type='search']");
    await searchInput.setValue("Apache-2.0");
    expect(card?.textContent).toContain("1 of 3");
    expect(card?.textContent).toContain("echarts");
    expect(card?.textContent).not.toContain("django");

    await searchInput.setValue("");
    const select = wrapper.find("select");
    await select.setValue("python");
    expect(card?.textContent).toContain("1 of 3");
    expect(card?.textContent).toContain("django");

    await searchInput.setValue("no-such-component");
    expect(card?.textContent).toContain("No component matches this filter.");
  });

  it("names how a component is included in the user's language and whose source a link is", async () => {
    about(ABOUT);
    const { wrapper } = await mountApp("/about");
    const card = wrapper.find("#about-components-title").element.closest(".card");
    expect(card?.textContent).toContain("Bundled frontend package");
    const link = wrapper.find("a[aria-label='Source of echarts']");
    expect(link.attributes("href")).toBe("https://echarts.apache.org/");
  });

  it("names the binaries a compiled-in component is part of", async () => {
    const crate = {
      name: "hyper",
      version: "1.7.0",
      ecosystem: "cargo",
      license: "MIT",
      inclusion: "Rust crate compiled into granian",
      kind: "rust_crate",
      part_of: "granian",
      source: "https://crates.io/crates/hyper/1.7.0",
      notice: "",
      texts: ["mit"],
    };
    const library = {
      ...crate,
      name: "openssl",
      version: "3.5.9",
      ecosystem: "native",
      license: "Apache-2.0",
      inclusion: "library compiled into CPython (_hashlib, _ssl)",
      kind: "native_library",
      part_of: "CPython (_hashlib, _ssl)",
      texts: ["apache", "unknown"],
    };
    about({
      ...ABOUT,
      components: [crate, library],
      notice_texts: { mit: "MIT text", apache: "Apache text" },
    });
    const { wrapper } = await mountApp("/about");
    const card = wrapper.find("#about-components-title").element.closest(".card");
    expect(card?.textContent).toContain("Rust crate compiled into granian");
    expect(card?.textContent).toContain("Library compiled into CPython (_hashlib, _ssl)");
    expect(card?.textContent).toContain("Compiled library");
    // LIC-05: the license texts each component ships with, from the texts the page holds once.
    const texts = wrapper
      .findAll("details")
      .filter((item) => item.text().startsWith("License texts"));
    expect(texts.map((item) => item.findAll("pre").map((pre) => pre.text()))).toEqual([
      ["MIT text"],
      ["Apache text"],
    ]);
  });

  it("draws a long list of components as a virtual list", async () => {
    const many = Array.from({ length: 250 }, (_, index) => ({
      name: `package-${index}`,
      version: "1.0.0",
      ecosystem: "debian",
      license: "GPL-2+",
      inclusion: "Debian runtime package",
      kind: "debian_runtime",
      part_of: "",
      source: "Debian snapshot",
      notice: "",
      texts: [],
    }));
    about({ ...ABOUT, components: many });
    const { wrapper } = await mountApp("/about");
    const list = wrapper.get(".about-components[role=list]");
    expect(list.attributes("aria-label")).toBe("Components");
    expect(wrapper.text()).toContain("250 of 250");
    // jsdom lays nothing out: only the rows that fit into no height (and the overscan) are drawn, never all.
    expect(wrapper.findAll(".about-components-row").length).toBeLessThan(250);
  });
});

describe("the metrics", () => {
  const series = (name: string, rating: string, count: number, total: number, largest: number) => ({
    name: "web_vital" as const,
    labels: { name, rating },
    count,
    total,
    largest,
  });
  const METRICS: MetricList = {
    schema_version: 1,
    series: [
      {
        name: "request",
        labels: { route: "api/v1/status", method: "GET", status: "200" },
        count: 4,
        total: 10,
        largest: 6.25,
      },
      {
        name: "request",
        labels: { route: "app/", method: "GET", status: "200" },
        count: 9,
        total: 90,
        largest: 30,
      },
      series("LCP", "good", 3, 3000, 1500),
      series("LCP", "poor", 1, 5000, 5000),
      series("CLS", "good", 2, 0.04, 0.03),
    ],
    next: null,
  };

  it("sum each web vital over its ratings", () => {
    const found = vitals(METRICS.series);
    expect(found.map((v) => v.name)).toEqual(["LCP", "CLS"]);
    expect(found[0]).toEqual({
      name: "LCP",
      count: 4,
      average: 2000,
      largest: 5000,
      ratings: { good: 3, "needs-improvement": 0, poor: 1 },
    });
  });

  it("show the web vitals and the requests, the most measured first", async () => {
    server.use(http.get("/api/v1/dir/metric", () => HttpResponse.json(METRICS)));
    const { wrapper } = await mountApp("/admin/metrics");
    const cards = wrapper.findAll(".row-cards .card").map((card) => card.text());
    expect(cards[0]).toContain("2,000 ms");
    expect(cards[0]).toContain("poor: 1");
    expect(cards[1]).toContain("0.02");
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows[0]).toContain("route=app/");
    expect(rows[1]).toContain("2.5 ms");
  });
});
