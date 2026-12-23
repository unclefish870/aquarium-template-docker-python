// What a user stores to sign in elsewhere (SEC-05, block user-secrets): the card of the profile only when the program
// asks for something, the page with every entry and its state, storing and replacing after the signed-in user's password
// without ever showing a secret, and removing after the dry run.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { UserSecretReport } from "../../src/api/generated";
import type { UserSecret } from "../../src/user-secrets/user-secrets";
import { enabled, mountApp as mounted, shown, typeInto, unmountAll } from "../app/mount";
import { answers, server, TEXTS } from "../server";

afterEach(unmountAll);

const WEBMAIL: UserSecret = {
  name: "webmail",
  state: "stored",
  with_login: true,
  login: "ada@example.org",
  changed: "2026-12-01T10:00:00+00:00",
};
const PHOTOS: UserSecret = {
  name: "photos",
  state: "missing",
  with_login: false,
  login: null,
  changed: null,
};
const RETIRED: UserSecret = { ...WEBMAIL, name: "retired", state: "unused", with_login: false };

/** The program asks for `webmail` and `photos`, as its texts name them, and lists these entries. */
function asking(...secrets: UserSecret[]): void {
  server.use(
    answers.userSecrets(secrets),
    answers.texts({
      ...TEXTS,
      texts: {
        ...TEXTS.texts,
        "user_secrets.name.webmail": "Webmail",
        "user_secrets.purpose.webmail": "Fetches your messages.",
        "user_secrets.name.photos": "Photo service",
        "user_secrets.purpose.photos": "Saves your pictures.",
      },
    }),
  );
}

async function mountApp(path = "/account/access-data") {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

type Page = Awaited<ReturnType<typeof mountApp>>["wrapper"];

const buttonOf = (page: Page, label: string) => page.find(`button[aria-label="${label}"]`);
const field = (page: Page, type: string) =>
  page.find<HTMLInputElement>(`form.card input[type=${type}]`);

/** Confirms the dialog with the signed-in user's password. */
async function confirmWith(label: string): Promise<void> {
  typeInto(await shown<HTMLInputElement>(".modal input[type=password]"), "mine");
  (await enabled(".modal button", label)).click();
  await flushPromises();
}

/** Answers the password, `edit` and `del user-secret`, and records what was asked. */
function acting(refused?: { message: string; argument: string }): string[] {
  const calls: string[] = [];
  const report = (changed: boolean): UserSecretReport => ({
    schema_version: 1,
    user: "ada",
    secret: WEBMAIL,
    changed,
  });
  server.use(
    http.post("/api/v1/confirmation", () => {
      calls.push("confirmation");
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("/api/v1/edit/user-secret", async ({ request }) => {
      calls.push(`edit ${JSON.stringify(await request.json())}`);
      return refused === undefined
        ? HttpResponse.json(report(true))
        : HttpResponse.json(
            { schema_version: 1, error: { ...refused, exit_code: 5, error_id: null } },
            { status: 422 },
          );
    }),
    http.delete("/api/v1/del/user-secret", ({ request }) => {
      const query = new URL(request.url).searchParams;
      calls.push(`del ${query}`);
      return HttpResponse.json(report(!query.has("dry_run")));
    }),
  );
  return calls;
}

describe("the way from the profile", () => {
  it("leads to the page and back when the program asks for something", async () => {
    asking(PHOTOS);
    const { wrapper, router } = await mountApp("/account");
    const link = wrapper.find("a[href='/app/account/access-data']");
    expect(link.text()).toBe("Manage access data");
    await link.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("userSecrets");
    expect(wrapper.find(".page-header a[href='/app/account']").text()).toBe("Back to my profile");
  });

  it("is not there without anything to store", async () => {
    const { wrapper } = await mountApp("/account");
    expect(wrapper.text()).not.toContain("My access data");
  });
});

describe("the signed-in user's access data", () => {
  it("lists every entry with its purpose and state, never a secret", async () => {
    asking(PHOTOS, RETIRED, { ...WEBMAIL, state: "unreadable" });
    const { wrapper } = await mountApp();
    const rows = wrapper.findAll("tbody tr").map((row) => row.text());
    expect(rows[0]).toContain("Photo service");
    expect(rows[0]).toContain("Saves your pictures.");
    expect(rows[0]).toContain("Not stored");
    expect(rows[1]).toContain("retired");
    expect(rows[1]).toContain("No longer used");
    expect(rows[2]).toContain("ada@example.org");
    expect(rows[2]).toContain("Store it again");
    expect(buttonOf(wrapper, "Remove Photo service").exists()).toBe(false);
    expect(buttonOf(wrapper, "Replace retired").exists()).toBe(false);
    expect(buttonOf(wrapper, "Remove retired").exists()).toBe(true);
  });

  it("says so when the program asks for nothing", async () => {
    const { wrapper } = await mountApp();
    expect(wrapper.text()).toContain("The program asks its users for no access data.");
  });

  it("says so when it could not be loaded", async () => {
    server.use(http.get("/api/v1/dir/user-secret", () => HttpResponse.error()));
    const { wrapper } = await mountApp();
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("Your access data could not be loaded."),
    );
  });

  it("stores a secret as it was typed, after the password", async () => {
    asking(PHOTOS);
    const calls = acting();
    const { wrapper } = await mountApp();
    await buttonOf(wrapper, "Add Photo service").trigger("click");
    expect(field(wrapper, "text").exists()).toBe(false); // no login name goes with it
    await field(wrapper, "password").setValue(" s3cret ");
    await wrapper.find("form.card").trigger("submit");
    await confirmWith("Store");
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(calls).toEqual(["confirmation", 'edit {"name":"photos","secret":" s3cret "}']);
    await vi.waitFor(() => expect(wrapper.find("form.card").exists()).toBe(false));
    expect(document.body.innerHTML).not.toContain("s3cret");
  });

  it("replaces an entry with its login name kept, the secret typed anew", async () => {
    asking(WEBMAIL);
    const calls = acting();
    const { wrapper } = await mountApp();
    await buttonOf(wrapper, "Replace Webmail").trigger("click");
    expect(field(wrapper, "text").element.value).toBe("ada@example.org");
    expect(field(wrapper, "password").element.value).toBe("");
    await wrapper.find("form.card").trigger("submit");
    expect(wrapper.text()).toContain("Please fill this in.");
    expect(calls).toEqual([]);
    await field(wrapper, "password").setValue("new");
    await wrapper.find("form.card").trigger("submit");
    await confirmWith("Store");
    await vi.waitFor(() =>
      expect(calls[1]).toBe('edit {"name":"webmail","secret":"new","login":"ada@example.org"}'),
    );
  });

  it("shows a refusal at the field it is about", async () => {
    asking(WEBMAIL);
    acting({ message: "This is no login name.", argument: "login" });
    const { wrapper } = await mountApp();
    await buttonOf(wrapper, "Replace Webmail").trigger("click");
    await field(wrapper, "password").setValue("new");
    await wrapper.find("form.card").trigger("submit");
    await confirmWith("Store");
    await vi.waitFor(() =>
      expect(wrapper.find(".invalid-feedback").text()).toBe("This is no login name."),
    );
    await wrapper
      .findAll("form.card button")
      .find((button) => button.text() === "Cancel")
      ?.trigger("click");
    expect(wrapper.find("form.card").exists()).toBe(false);
  });

  it("removes an entry after the dry run and the password", async () => {
    asking(WEBMAIL);
    const calls = acting();
    const { wrapper } = await mountApp();
    await buttonOf(wrapper, "Remove Webmail").trigger("click");
    await shown(".modal li", "The access data Webmail of ada would be removed.");
    await confirmWith("Remove");
    await vi.waitFor(() => expect(calls).toHaveLength(3));
    expect(calls).toEqual([
      "del name=webmail&dry_run=true",
      "confirmation",
      "del name=webmail&confirm=true",
    ]);
  });
});
