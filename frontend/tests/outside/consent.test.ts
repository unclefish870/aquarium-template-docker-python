// The consent page of an MCP client (UI-03, MCP-05, SEC-09, block `external-access`): who asks and where it sends the
// user back, the role and the expiry; "Allow" asks for the signed-in user's password unless it was confirmed a few
// minutes ago, then sends the real form to `/o/authorize/`, which Django answers with the way back to the client.
import { HttpResponse, http } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ConsentIsland from "../../src/outside/ConsentIsland.vue";
import { fill, mountIsland, refusal, send, unmountAll } from "../islands/mount";
import { server } from "../server";

const FORM = {
  redirect_uri: "http://127.0.0.1:33418/callback",
  client_id: "a-client",
  state: "s-1",
  response_type: "code",
  code_challenge: "challenge",
  code_challenge_method: "S256",
  resource: "https://nas.example/mcp",
};

const START = {
  client: "Claude Code",
  host: "127.0.0.1:33418",
  resource: "nas.local:8081",
  origin: null,
  user: "ben",
  roles: [
    { name: "read", admin_level: false },
    { name: "maintenance", admin_level: true },
  ],
  days: 90,
  replaces: null,
  confirmed: true,
  confirmation_minutes: 5,
  action: "/o/authorize/",
  form: FORM,
};

// What the page sent, field by field, each time it sent its form.
let sent: Record<string, string>[] = [];

beforeEach(() => {
  sent = [];
  document.cookie = "aquarium_csrf=the-csrf-token";
  vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function (
    this: HTMLFormElement,
  ) {
    sent.push(Object.fromEntries(new FormData(this)) as Record<string, string>);
  });
});

afterEach(() => {
  unmountAll();
  vi.useRealTimers();
});

describe("the consent island", () => {
  it("names the client, the host it sends back to and the user, and offers the user's roles", async () => {
    const { wrapper } = await mountIsland(ConsentIsland, START);
    expect(wrapper.find("h1").text()).toBe("Connect an AI client");
    expect(wrapper.text()).toContain(
      "Claude Code wants to work with aquarium in your name, ben, over MCP.",
    );
    expect(wrapper.find("[data-consent-host]").text()).toBe("127.0.0.1:33418");
    expect(wrapper.find("[data-consent-resource]").text()).toBe(
      "It gets a token for MCP at nas.local:8081 only.",
    );
    expect(wrapper.text()).toContain("The client registered itself; its name is its own claim.");
    const roles = wrapper.findAll('select[id$="-role"] option').map((one) => one.text());
    expect(roles).toEqual(["read", "maintenance"]);
    expect((wrapper.find('select[id$="-expiry"]').element as HTMLSelectElement).value).toBe("90");
    expect(wrapper.find(".alert-info").text()).toContain("never manages users");
  });

  it("sends the real form with the role, the expiry and the CSRF token when confirmed shortly before", async () => {
    const { wrapper } = await mountIsland(ConsentIsland, START);
    await send(wrapper, "Allow");
    expect(sent).toEqual([
      {
        csrfmiddlewaretoken: "the-csrf-token",
        ...FORM,
        scope: "read",
        allow: "true",
        days: "90",
      },
    ]);
    const form = wrapper.find("form[hidden]").element as HTMLFormElement;
    expect([form.method, form.getAttribute("action")]).toEqual(["post", "/o/authorize/"]);
  });

  it("warns plainly for a role with commands of the level admin, and sends never", async () => {
    const { wrapper } = await mountIsland(ConsentIsland, START);
    await wrapper.find('select[id$="-role"]').setValue("maintenance");
    await wrapper.find('select[id$="-expiry"]').setValue("never");
    expect(wrapper.find(".alert-warning").text()).toContain("holds commands of the level admin");
    await send(wrapper, "Allow");
    expect(sent[0]).toMatchObject({ scope: "maintenance", never: "true" });
    expect(sent[0]).not.toHaveProperty("days");
  });

  it("asks for the password first, confirms it, then allows", async () => {
    const confirmed: unknown[] = [];
    server.use(
      http.post("/api/v1/confirmation", async ({ request }) => {
        confirmed.push(await request.json());
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { wrapper } = await mountIsland(ConsentIsland, { ...START, confirmed: false });
    expect(wrapper.find('input[type="password"]').exists()).toBe(false);
    await send(wrapper, "Allow");
    expect(sent).toEqual([]);
    const field = wrapper.find('input[type="password"]');
    expect(document.activeElement).toBe(field.element);
    await fill(wrapper, { password: "ben's long phrase" });
    await send(wrapper, "Confirm and allow");
    expect(confirmed).toEqual([{ password: "ben's long phrase" }]);
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ allow: "true", scope: "read" });
  });

  it("asks again once the confirmation ran out while the page stayed open", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper } = await mountIsland(ConsentIsland, START);
    vi.advanceTimersByTime(5 * 60_000);
    await send(wrapper, "Allow");
    expect(sent).toEqual([]);
    expect(wrapper.find('input[type="password"]').exists()).toBe(true);
  });

  it("shows a wrong password at its field and sends nothing", async () => {
    const wrong = refusal(403, "The password is wrong.", "password");
    server.use(http.post("/api/v1/confirmation", () => HttpResponse.json(wrong.body, wrong.init)));
    const { wrapper } = await mountIsland(ConsentIsland, { ...START, confirmed: false });
    await send(wrapper, "Allow");
    await fill(wrapper, { password: "wrong" });
    await send(wrapper, "Confirm and allow");
    expect(wrapper.find(".invalid-feedback").text()).toBe("The password is wrong.");
    expect(sent).toEqual([]);
  });

  it("counts the throttle's wait down with the button locked", async () => {
    const wait = refusal(429, "Too many wrong passwords.", null, { "Retry-After": "30" });
    server.use(http.post("/api/v1/confirmation", () => HttpResponse.json(wait.body, wait.init)));
    const { wrapper } = await mountIsland(ConsentIsland, { ...START, confirmed: false });
    await send(wrapper, "Allow");
    await fill(wrapper, { password: "wrong" });
    await send(wrapper, "Confirm and allow");
    expect(wrapper.find(".alert-warning").text()).toContain("Try again in 30 s.");
    expect((wrapper.find('button[type="submit"]').element as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("denies without asking for the password", async () => {
    const { wrapper } = await mountIsland(ConsentIsland, { ...START, confirmed: false });
    const deny = wrapper.findAll("button").find((one) => one.text().includes("Deny"));
    await deny?.trigger("click");
    expect(sent).toHaveLength(1);
    expect(sent[0]).not.toHaveProperty("allow");
    expect(sent[0]).toMatchObject({ state: "s-1", scope: "read" });
  });

  it("names the address an administrator allowed and the connection it replaces", async () => {
    const origin = "https://claude.ai/oauth/mcp-oauth-client-metadata";
    const { wrapper } = await mountIsland(ConsentIsland, {
      ...START,
      origin,
      replaces: "claude-code",
    });
    expect(wrapper.text()).toContain(
      `An administrator allowed this client by its address ${origin}.`,
    );
    expect(wrapper.text()).toContain("You connected this client before as claude-code.");
  });

  it("allows nothing when the user's role leaves no role for a connection", async () => {
    const { wrapper } = await mountIsland(ConsentIsland, { ...START, roles: [] });
    expect(wrapper.find(".alert-warning").text()).toContain(
      "Your role allows no role for a connection.",
    );
    expect((wrapper.find('button[type="submit"]').element as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(wrapper.find('select[id$="-role"]').exists()).toBe(false);
  });
});
