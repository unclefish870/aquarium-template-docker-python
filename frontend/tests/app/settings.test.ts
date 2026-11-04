// The settings page (UI-08, FMT-10): fields from the definition, values of a subject as `set` shows them, changes
// with the version they were read at, and the settings document with a dry run that shows every change.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import type { SettingsImport } from "../../src/api/generated";
import { invalid, type Setting } from "../../src/app/settings";
import SettingField from "../../src/components/SettingField.vue";
import { answers, DEFINITION, MEMBER, SETTINGS, server } from "../server";
import { enabled, mountApp as mounted, mountPart, shown, unmountAll } from "./mount";

async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

// The combo box scrolls its highlighted option into view, which jsdom cannot.
beforeAll(() => {
  Element.prototype.scrollIntoView = () => undefined;
});
afterEach(unmountAll);

type Wrapper = Awaited<ReturnType<typeof mountApp>>["wrapper"];

/** The form of one setting, by its key. */
const field = (wrapper: Wrapper, key: string) =>
  wrapper.findAll(".setting-field").find((form) => form.find("code").text() === key);

function recordedSets() {
  const calls: { body: Record<string, unknown>; ifMatch: string | null }[] = [];
  server.use(
    http.post("/api/v1/set", async ({ request }) => {
      calls.push({
        body: (await request.json()) as Record<string, unknown>,
        ifMatch: request.headers.get("If-Match"),
      });
      return HttpResponse.json({ ...SETTINGS, changed: true, version: 8 });
    }),
  );
  return calls;
}

/** The "Undo" of a message, once the message is there. */
const undoButton = () => enabled(".toast button", "Undo");

/** A button of the dialog, by its label, once the dialog is open. */
const dialogButton = (label: string) => enabled(".modal button", label);

describe("the settings page", () => {
  it("shows every group and setting of the program with where its value comes from", async () => {
    const { wrapper } = await mountApp("/admin/settings");
    expect(wrapper.find("h1").text()).toBe("Settings");
    expect(wrapper.findAll(".card-title").map((title) => title.text())).toEqual([
      "Interface",
      "Logging",
      "Web interface",
      "Settings document",
    ]);
    const theme = field(wrapper, "ui.theme");
    expect(theme?.find("label").text()).toBe("Theme");
    expect(theme?.text()).toContain("(stored for the program; default: system)");
    expect(theme?.find("select").element.value).toBe("dark");
    expect(field(wrapper, "ui.language")?.text()).toContain("(the default)");
    const level = field(wrapper, "log.level");
    expect(level?.text()).toContain("The environment variable LOG_LEVEL sets it");
    expect(level?.find("select").attributes("disabled")).toBeDefined();
    expect(level?.find("button").exists()).toBe(false);
  });

  it("stores a value with the version it read, and says when it needs a restart", async () => {
    const calls = recordedSets();
    const { wrapper } = await mountApp("/admin/settings");
    const files = field(wrapper, "log.files");
    expect(files?.find("button[type=submit]").attributes("disabled")).toBeDefined();
    await files?.find("input[type=checkbox]").setValue(true);
    await files?.trigger("submit");
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({ body: { key: "log.files", value: "true" }, ifMatch: '"7"' });
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain(
        "Saved: log.files. It takes effect after the container restarts.",
      ),
    );
  });

  it("offers to undo a change: the value stored before comes back, or none, at the version it left", async () => {
    const calls: { body: Record<string, unknown>; ifMatch: string | null }[] = [];
    const before = {
      "log.files": { key: "log.files", value: "false", default: "false", source: "default" },
      "ui.theme": { key: "ui.theme", value: "dark", default: "system", source: "system" },
    } as const;
    server.use(
      http.post("/api/v1/set", async ({ request }) => {
        const body = (await request.json()) as { key: keyof typeof before };
        calls.push({ body, ifMatch: request.headers.get("If-Match") });
        return HttpResponse.json({
          ...SETTINGS,
          changed: true,
          version: 8 + calls.length,
          before: [before[body.key]],
        });
      }),
    );
    const { wrapper } = await mountApp("/admin/settings");
    await field(wrapper, "log.files")?.find("input[type=checkbox]").setValue(true);
    await field(wrapper, "log.files")?.trigger("submit");
    (await undoButton()).click();
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("log.files is as before again."),
    );
    await field(wrapper, "ui.theme")?.find("select").setValue("light");
    await field(wrapper, "ui.theme")?.trigger("submit");
    await vi.waitFor(() => expect(calls).toHaveLength(3));
    (await undoButton()).click();
    await vi.waitFor(() => expect(calls).toHaveLength(4));
    expect(calls.map((call) => [call.body, call.ifMatch])).toEqual([
      [{ key: "log.files", value: "true" }, '"7"'],
      [{ key: "log.files", reset: true }, '"9"'],
      [{ key: "ui.theme", value: "light" }, '"7"'],
      [{ key: "ui.theme", value: "dark" }, '"11"'],
    ]);
  });

  it("goes back to the default from a value stored for the program", async () => {
    const calls = recordedSets();
    const { wrapper } = await mountApp("/admin/settings");
    const reset = field(wrapper, "ui.theme")
      ?.findAll("button")
      .find((button) => button.text() === "Back to the default");
    await reset?.trigger("click");
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]?.body).toEqual({ key: "ui.theme", reset: true });
  });

  it("checks a value as the definition says before it sends it", async () => {
    const calls = recordedSets();
    const { wrapper } = await mountApp("/admin/settings");
    const hosts = field(wrapper, "web.allowed_hosts");
    await hosts?.find("input").setValue("nas.local; other");
    await hosts?.trigger("submit");
    await flushPromises();
    expect(hosts?.text()).toContain("This value is not valid.");
    expect(calls).toEqual([]);
  });

  it("shows the values of a role, which only stores the settings of its scope", async () => {
    const asked: string[] = [];
    server.use(
      http.get("/api/v1/set", ({ request }) => {
        asked.push(new URL(request.url).search);
        return HttpResponse.json({ ...SETTINGS, entries: SETTINGS.entries.slice(0, 2) });
      }),
    );
    const { wrapper } = await mountApp("/admin/settings");
    const subject = wrapper.find("input[role=combobox]");
    await subject.setValue("Role user");
    (await shown("[role=option]", "Role user")).click();
    await flushPromises();
    await flushPromises();
    expect(asked).toContain("?role=user");
    expect(wrapper.findAll(".setting-field").map((form) => form.find("code").text())).toEqual([
      "ui.language",
      "ui.theme",
    ]);
  });

  it("imports a document after a dry run that shows every change", async () => {
    const preview: SettingsImport = {
      schema_version: 1,
      file: "/storage/exports/nas.xml",
      values: 2,
      changes: [
        {
          value: { scope: "role", subject: "user", key: "ui.theme", value: "dark" },
          before: "system",
        },
      ],
      skipped: [
        {
          value: { scope: "user", subject: "cleo", key: "ui.language", value: "de" },
          reason: "account_unknown",
        },
      ],
      changed: false,
    };
    const calls: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/import/setting", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        calls.push(body);
        return HttpResponse.json({ ...preview, changed: body.confirm === true });
      }),
    );
    const { wrapper } = await mountApp("/admin/settings");
    await wrapper.find("input.code-input").setValue("nas.xml");
    await (wrapper.find("input.code-input").element as HTMLInputElement).form?.dispatchEvent(
      new Event("submit"),
    );
    await shown(".modal del");
    const dialog = document.querySelector(".modal")?.textContent ?? "";
    expect(dialog).toContain("role user ui.theme");
    expect(document.querySelector(".modal del")?.textContent).toBe("removed: system");
    expect(document.querySelector(".modal ins")?.textContent).toBe("added: dark");
    expect(dialog).toContain("left out: user cleo ui.language (account_unknown)");
    (await dialogButton("Import")).click();
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual([
      { name: "nas.xml", dry_run: true },
      { name: "nas.xml", confirm: true },
    ]);
  });

  it("is for administrators only", async () => {
    server.use(answers.session(MEMBER));
    const { router } = await mountApp("/admin/settings");
    expect(router.currentRoute.value.name).toBe("status");
  });
});

describe("the check of a value", () => {
  const t = (key: string, params?: Record<string, string | number>) =>
    `${key} ${JSON.stringify(params ?? {})}`;
  const all = DEFINITION.groups.flatMap((group) => group.settings);
  const find = (key: string) => all.find((setting) => setting.key === key) as Setting;
  const count: Setting = {
    ...find("log.files"),
    key: "jobs.workers",
    type: "int",
    minimum: 1,
    maximum: 8,
  };

  it("takes what the server takes", () => {
    expect(invalid(find("log.files"), "true", t)).toBeNull();
    expect(invalid(find("log.level"), "debug", t)).toBeNull();
    expect(invalid(find("web.allowed_hosts"), "nas.local, photos.example.org", t)).toBeNull();
    expect(invalid(find("web.allowed_hosts"), "", t)).toBeNull();
    expect(invalid(count, "8", t)).toBeNull();
  });

  it("names what is wrong", () => {
    expect(invalid(find("log.files"), "yes", t)).toBe("vue.form.invalid {}");
    expect(invalid(find("log.level"), "loud", t)).toBe("vue.form.invalid {}");
    expect(invalid(find("web.allowed_hosts"), "a b", t)).toBe("vue.form.invalid {}");
    expect(invalid(count, "0", t)).toBe('vue.form.too_small {"minimum":1}');
    expect(invalid(count, "9", t)).toBe('vue.form.too_big {"maximum":8}');
    expect(invalid(count, "1.5", t)).toBe("vue.form.invalid {}");
  });
});

describe("a setting with the widget code", () => {
  const filters: Setting = {
    key: "log.filters",
    group: "log",
    type: "string",
    default: "{}",
    scopes: ["system"],
    change: "admin",
    label: "settings.label.log.filters",
    help: "settings.help.log.filters",
    widget: "code",
    restart: false,
    environment: null,
    minimum: null,
    maximum: null,
    pattern: null,
    choices: [],
    language: "json",
  };
  const entry = { key: "log.filters", value: '{"a": 1}', default: "{}", source: "system" as const };

  it("shows its value in the code editor and the server's refusal as a mark of the text", async () => {
    const wrapper = await mountPart(SettingField, {
      setting: filters,
      entry,
      scope: "system",
      busy: false,
      refused: "The value of log.filters is no valid JSON: Expecting value",
    });
    await vi.waitFor(() => expect(document.querySelector(".cm-content")).not.toBeNull());
    await vi.waitFor(() => expect(document.querySelector(".cm-lintRange-error")).not.toBeNull());
    expect(document.querySelector(".cm-content")?.textContent).toBe('{"a": 1}');
    expect(document.querySelector(".cm-content")?.getAttribute("aria-invalid")).toBe("true");
    expect(wrapper.find(".invalid-feedback").text()).toContain("no valid JSON");
    expect(wrapper.find("label").attributes("for")).toBeUndefined();
  });

  it("shows a refusal of the server at the field, not as a message", async () => {
    const refusal = {
      message: "The value of web.allowed_hosts is wrong.",
      exit_code: 5,
      error_id: null,
      argument: "value",
    };
    server.use(
      http.post("/api/v1/set", () =>
        HttpResponse.json({ schema_version: 1, error: refusal }, { status: 400 }),
      ),
    );
    const { wrapper } = await mountApp("/admin/settings");
    const hosts = field(wrapper, "web.allowed_hosts");
    await hosts?.find("input").setValue("nas.local");
    await hosts?.trigger("submit");
    await flushPromises();
    expect(hosts?.find(".invalid-feedback").text()).toBe(
      "The value of web.allowed_hosts is wrong.",
    );
    expect(document.querySelector(".toast")).toBeNull();
  });
});
