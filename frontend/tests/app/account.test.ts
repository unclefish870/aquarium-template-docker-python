// The signed-in user's account (UI-08, SEC-09): a new password after the current one, with its strength; the
// preferences, own or inherited, with the way back to the inherited one; the preferences as a file to download and to
// import.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SettingsView } from "../../src/api/generated";
import { strength } from "../../src/components/password";
import { answers, MEMBER, server } from "../server";
import { enabled, mountApp as mounted, shown, unmountAll } from "./mount";

async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

/** Sends the form a field belongs to. */
async function submit(field: { element: Element } | undefined): Promise<void> {
  field?.element.closest("form")?.dispatchEvent(new Event("submit"));
  await flushPromises();
}

/** The account's preferences as `set --user <itself>` shows them: its own theme, the inherited language. */
const PREFERENCES: SettingsView = {
  schema_version: 1,
  entries: [
    { key: "ui.language", value: "en", default: "en", source: "default" },
    { key: "ui.theme", value: "dark", default: "system", source: "user" },
  ],
  changed: false,
  version: 3,
  before: [],
};

function preferences() {
  const sent: Record<string, unknown>[] = [];
  const asked: string[] = [];
  const versions: (string | null)[] = [];
  server.use(
    http.get("/api/v1/set", ({ request }) => {
      asked.push(new URL(request.url).search);
      return HttpResponse.json(PREFERENCES);
    }),
    http.post("/api/v1/set", async ({ request }) => {
      const body = (await request.json()) as { key: string; value?: string };
      sent.push(body);
      versions.push(request.headers.get("If-Match"));
      const before = PREFERENCES.entries.find((entry) => entry.key === body.key);
      const after = { ...before, value: body.value ?? before?.default, source: "user" };
      return HttpResponse.json({
        ...PREFERENCES,
        entries: [after],
        changed: true,
        version: 4,
        before: [before],
      });
    }),
  );
  return { sent, asked, versions };
}

describe("the user page", () => {
  it("is everyone's, reached from the user's menu", async () => {
    server.use(answers.session(MEMBER));
    preferences();
    const { wrapper, router } = await mountApp("/account");
    expect(router.currentRoute.value.name).toBe("account");
    expect(wrapper.find("h1").text()).toBe("My profile");
    expect(wrapper.find(".page-pretitle").text()).toBe("ben");
    const menu = wrapper.findAll(".dropdown-menu a").map((link) => link.text());
    expect(menu).toContain("My profile");
  });

  it("offers a preference only once its choices are there", async () => {
    preferences();
    let answer = (): void => undefined;
    const later = new Promise<void>((resolve) => {
      answer = resolve;
    });
    // The first handler only waits; the one of the test server answers after it.
    server.use(
      http.get("/api/v1/settings/definition", async () => await later.then(() => undefined)),
    );
    const { wrapper } = await mountApp("/account");
    const theme = () => wrapper.find("select").element as HTMLSelectElement;
    expect(theme().disabled).toBe(true);
    answer();
    await vi.waitFor(() => expect(theme().disabled).toBe(false));
    expect(theme().value).toBe("dark");
  });

  it("changes the password after confirming the current one", async () => {
    preferences();
    const calls: string[] = [];
    server.use(
      http.post("/api/v1/confirmation", async ({ request }) => {
        calls.push(`confirm ${JSON.stringify(await request.json())}`);
        return new HttpResponse(null, { status: 204 });
      }),
      http.post("/api/v1/edit/password", async ({ request }) => {
        calls.push(`edit ${JSON.stringify(await request.json())}`);
        return HttpResponse.json({
          schema_version: 1,
          name: "ada",
          changed: true,
          signed_out: 1,
          cleanups_due: [],
        });
      }),
    );
    const { wrapper } = await mountApp("/account");
    const fields = wrapper.findAll("input[type=password]");
    await fields[0]?.setValue("old phrase");
    await fields[1]?.setValue("a much longer phrase");
    await fields[2]?.setValue("a much longer phrase");
    await submit(fields[0]);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual([
      'confirm {"password":"old phrase"}',
      'edit {"password":"a much longer phrase"}',
    ]);
    await vi.waitFor(() => expect(document.body.textContent).toContain("Password saved."));
    expect((fields[0]?.element as HTMLInputElement).value).toBe("");
  });

  it("says when the repetition differs or the current password is wrong, at the field", async () => {
    preferences();
    server.use(
      http.post("/api/v1/confirmation", () =>
        HttpResponse.json(
          {
            schema_version: 1,
            error: {
              message: "The password is wrong.",
              exit_code: 2,
              error_id: null,
              argument: "password",
            },
          },
          { status: 403 },
        ),
      ),
    );
    const { wrapper } = await mountApp("/account");
    const fields = wrapper.findAll("input[type=password]");
    await fields[0]?.setValue("old phrase");
    await fields[1]?.setValue("one phrase");
    await fields[2]?.setValue("another phrase");
    await submit(fields[0]);
    await flushPromises();
    expect(wrapper.text()).toContain("The two new passwords differ.");
    await fields[2]?.setValue("one phrase");
    await submit(fields[0]);
    await flushPromises();
    await flushPromises();
    expect(fields[0]?.classes()).toContain("is-invalid");
    expect(wrapper.text()).toContain("The password is wrong.");
  });

  it("chooses a preference, and goes back to the inherited one", async () => {
    server.use(answers.session(MEMBER));
    const { sent, asked, versions } = preferences();
    const { wrapper } = await mountApp("/account");
    expect(asked).toContain("?user=ben"); // its own, as everyone may read them
    const [theme, language] = wrapper.findAll("select");
    expect((theme?.element as HTMLSelectElement).value).toBe("dark");
    expect(wrapper.text()).toContain("(chosen by the user)");
    expect(wrapper.text()).toContain("(inherited)");
    await theme?.setValue("light");
    await vi.waitFor(() =>
      expect(sent).toEqual([{ key: "ui.theme", value: "light", user: "ben" }]),
    );
    // aquarium:begin language de
    await language?.setValue("de");
    await vi.waitFor(() =>
      expect(sent[1]).toEqual({ key: "ui.language", value: "de", user: "ben" }),
    );
    // aquarium:end language de
    expect(language?.exists()).toBe(true);
    const back = wrapper
      .findAll("button")
      .find((button) => button.text() === "Back to the inherited value");
    await back?.trigger("click");
    await vi.waitFor(() =>
      expect(sent.at(-1)).toEqual({ key: "ui.theme", reset: true, user: "ben" }),
    );
    expect(versions.every((v) => v === '"3"')).toBe(true); // the version the page read
  });
});

describe("the preferences as a file", () => {
  it("exports the signed-in user's preferences and hands them to the browser's download", async () => {
    preferences();
    const asked: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/export/preference", async ({ request }) => {
        asked.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({
          schema_version: 1,
          account: "anna",
          values: 6,
          file: "app-preferences-1.json",
        });
      }),
    );
    const clicked: string[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      clicked.push(this.getAttribute("href") ?? "");
    });
    const { wrapper } = await mountApp("/account");
    const button = wrapper.findAll("button").find((one) => one.text() === "Export");
    await button?.trigger("click");
    await vi.waitFor(() =>
      expect(clicked).toEqual(["/api/v1/downloads/export/app-preferences-1.json"]),
    );
    expect(asked).toEqual([{ user: "ada" }]);
    click.mockRestore();
  });

  it("imports an uploaded document for the signed-in user's account after a dry run", async () => {
    preferences();
    const calls: Record<string, unknown>[] = [];
    server.use(
      http.post("/api/v1/import/preference", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        calls.push(body);
        return HttpResponse.json({
          schema_version: 1,
          file: "mine.json",
          values: 1,
          changes: [
            {
              value: { scope: "user", subject: "anna", key: "ui.theme", value: "light" },
              before: "dark",
            },
          ],
          skipped: [],
          changed: body.confirm === true,
          documents: [],
        });
      }),
    );
    const { wrapper } = await mountApp("/account");
    const zone = wrapper.findComponent({ name: "UploadZone" });
    expect(zone.props("purpose")).toBe("preference");
    zone.vm.$emit("done", { preference: "mine.json" }, "1", new File([], "mine.json"));
    await shown(".modal ins");
    expect(document.querySelector(".modal ins")?.textContent).toBe("added: light");
    (await enabled(".modal button", "Import")).click();
    await vi.waitFor(() =>
      expect(calls).toEqual([
        { name: "mine.json", user: "ada", dry_run: true },
        { name: "mine.json", user: "ada", confirm: true },
      ]),
    );
    await vi.waitFor(() => expect(document.body.textContent).toContain("Took over 1 preference."));
  });
});

describe("the undo of a preference", () => {
  const undo = async () => (await enabled(".toast button", "Undo")).click();

  it("sets the user's own value again, or lets it inherit again", async () => {
    const { sent, versions } = preferences();
    const { wrapper } = await mountApp("/account");
    const [theme, language] = wrapper.findAll("select");
    expect(language?.exists()).toBe(true);
    await theme?.setValue("light");
    await undo();
    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(sent.slice(0, 2)).toEqual([
      { key: "ui.theme", value: "light", user: "ada" },
      { key: "ui.theme", value: "dark", user: "ada" },
    ]);
    expect(versions.slice(0, 2)).toEqual(['"3"', '"4"']);
    // aquarium:begin language de
    await language?.setValue("de");
    await undo();
    await vi.waitFor(() => expect(sent).toHaveLength(4));
    expect(sent.slice(2)).toEqual([
      { key: "ui.language", value: "de", user: "ada" },
      { key: "ui.language", reset: true, user: "ada" },
    ]);
    expect(versions).toEqual(['"3"', '"4"', '"3"', '"4"']); // an undo at the version its change left
    // aquarium:end language de
    await vi.waitFor(() =>
      expect(document.body.textContent).toContain("Your preferences are as before again."),
    );
  });
});

describe("the strength of a password", () => {
  it("rises with what is hard to guess, and counts the user's name as guessable", async () => {
    expect(await strength("password", [])).toBe(0);
    expect(await strength("correct horse battery staple", [])).toBeGreaterThanOrEqual(3);
    expect(await strength("Kwaltrop93Fenn", ["Kwaltrop93Fenn"])).toBeLessThan(
      await strength("Kwaltrop93Fenn", []),
    );
  });

  it("knows the common passwords and words from its dictionaries", async () => {
    // Loaded anew here, so that the dictionaries are this test's own, not those an earlier test loaded.
    vi.resetModules();
    const fresh = (await import("../../src/components/password")).strength;
    // Without the dictionaries both would count as fairly strong (2 and 4).
    expect(await fresh("iloveyou", [])).toBe(0);
    // aquarium:begin language de
    expect(await fresh("Schmetterling", [])).toBeLessThanOrEqual(1);
    // aquarium:end language de
  });
});
