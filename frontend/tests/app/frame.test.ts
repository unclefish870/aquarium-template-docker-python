// What the frame gives every view (STK-02, UI-05): the user's theme, the command palette and the shortcut help
// on the keyboard, the notices for a lost connection, a recovering program and a new version.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Session, SettingsView } from "../../src/api/generated";
import { FIRST_TRY } from "../../src/app/connection";
import { useUpdates } from "../../src/app/updates";
import { answers, SESSION, server, TEXTS } from "../server";
import { mountApp, shown, unmountAll } from "./mount";

afterEach(() => {
  unmountAll();
  vi.useRealTimers();
  delete document.documentElement.dataset.bsTheme;
  localStorage.clear();
});

function press(
  key: string,
  options: KeyboardEventInit = {},
  target: EventTarget = document.body,
): void {
  target.dispatchEvent(
    new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...options }),
  );
}

/** The dialog with the title `title` as it is now, open or not. */
const dialogNow = (title: string) =>
  [...document.querySelectorAll(".modal")].find((modal) => modal.textContent?.includes(title));

/** The dialog with the title `title`, once it is open. */
const dialog = async (title: string) =>
  (await shown(".modal-title", title)).closest(".modal") as HTMLElement;

describe("the theme", () => {
  it("follows the device without a choice and shows the user's choice on <html>", async () => {
    await mountApp("/");
    expect(document.documentElement.dataset.bsTheme).toBeUndefined();
    unmountAll();
    server.use(answers.session({ ...SESSION, account: { ...SESSION.account, theme: "dark" } }));
    await mountApp("/");
    expect(document.documentElement.dataset.bsTheme).toBe("dark");
  });

  it("starts in the theme shown last, before the session says the user's", async () => {
    localStorage.setItem("aquarium.theme", "dark");
    let answer = () => {};
    const session = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get("/api/v1/session", async () => {
        await session;
        return HttpResponse.json(SESSION);
      }),
    );
    await mountApp("/");
    expect(document.documentElement.dataset.bsTheme).toBe("dark");
    answer(); // the call ends within its test (tests/setup.ts)
  });

  it("remembers the user's theme for the next start", async () => {
    server.use(answers.session({ ...SESSION, account: { ...SESSION.account, theme: "light" } }));
    await mountApp("/");
    expect(localStorage.getItem("aquarium.theme")).toBe("light");
  });

  it("stores a new choice with set --user and shows it at once", async () => {
    let theme: Session["account"]["theme"] = "system";
    const sent: unknown[] = [];
    server.use(
      http.get("/api/v1/session", () =>
        HttpResponse.json({ ...SESSION, account: { ...SESSION.account, theme } }),
      ),
      http.post("/api/v1/set", async ({ request }) => {
        const body = (await request.json()) as { value: typeof theme };
        sent.push(body, request.headers.get("If-Match"));
        theme = body.value;
        const entry = { key: "ui.theme", value: theme, default: "system", source: "user" as const };
        return HttpResponse.json<SettingsView>({
          schema_version: 1,
          entries: [entry],
          changed: true,
          version: 2,
          before: [{ ...entry, value: "system", source: "default" }],
        });
      }),
    );
    const { wrapper } = await mountApp("/");
    const items = wrapper.findAll(".theme-switch .dropdown-menu button");
    expect(items.map((item) => item.text())).toEqual(["Light", "Dark", "As the device is set"]);
    expect(items.map((item) => item.attributes("role"))).toEqual(Array(3).fill("menuitemradio"));
    expect(items[2]?.attributes("aria-checked")).toBe("true");
    await items[0]?.trigger("click");
    await vi.waitFor(() =>
      // At the version of the settings it read right before.
      expect(sent).toEqual([{ key: "ui.theme", value: "light", user: "ada" }, '"7"']),
    );
    expect(document.documentElement.dataset.bsTheme).toBe("light");
    await vi.waitFor(() =>
      expect(
        wrapper.findAll(".theme-switch .dropdown-menu button")[0]?.attributes("aria-checked"),
      ).toBe("true"),
    );
  });
});

describe("the theme from the command palette", () => {
  it("is stored the same way, and says so when that fails", async () => {
    const report = { message: "Too many calls.", exit_code: 7, error_id: null, argument: null };
    server.use(
      http.post("/api/v1/set", () =>
        HttpResponse.json({ schema_version: 1, error: report }, { status: 429 }),
      ),
    );
    await mountApp("/");
    press("k", { ctrlKey: true });
    const field = (await dialog("Commands and views")).querySelector<HTMLInputElement>(
      "input[role=combobox]",
    );
    if (field === null) {
      throw new Error("no palette");
    }
    field.value = "dark";
    field.dispatchEvent(new Event("input"));
    await flushPromises();
    press("Enter", {}, field);
    await vi.waitFor(() =>
      expect(
        [...document.querySelectorAll(".toast")].map((toast) => toast.textContent?.trim()),
      ).toContain("Too many calls."),
    );
    expect(document.documentElement.dataset.bsTheme).toBeUndefined();
  });
});

describe("the keyboard", () => {
  it("opens the command palette with Ctrl+K and ⌘K, and goes where Enter says", async () => {
    const { router } = await mountApp("/");
    press("k", { ctrlKey: true });
    const palette = await dialog("Commands and views");
    const field = palette.querySelector<HTMLInputElement>("input[role=combobox]");
    if (field === null) {
      throw new Error("no field in the palette");
    }
    field.value = "events";
    field.dispatchEvent(new Event("input"));
    await flushPromises();
    const hits = [...palette.querySelectorAll("[role=option]")].map((hit) =>
      hit.textContent?.trim(),
    );
    expect(hits[0]).toContain("Events");
    expect(field.getAttribute("aria-activedescendant")).toBe(
      palette.querySelector("[role=option]")?.id,
    );
    press("Enter", {}, field);
    await flushPromises();
    expect(router.currentRoute.value.name).toBe("events");
    press("k", { metaKey: true });
    expect((await dialog("Commands and views")).querySelector("input")).not.toBeNull();
  });

  it("moves through the hits with the arrow keys", async () => {
    await mountApp("/");
    press("k", { ctrlKey: true });
    const palette = await dialog("Commands and views");
    const field = palette.querySelector<HTMLInputElement>("input[role=combobox]");
    const selected = () => palette.querySelector("[aria-selected=true]")?.textContent;
    const first = selected();
    press("ArrowDown", {}, field ?? document.body);
    await flushPromises();
    expect(selected()).not.toBe(first);
    press("ArrowUp", {}, field ?? document.body);
    await flushPromises();
    expect(selected()).toBe(first);
  });

  it("shows the shortcuts with ?, but not while typing into a field", async () => {
    await mountApp("/");
    const input = document.createElement("input");
    document.body.append(input);
    press("?", {}, input);
    await flushPromises();
    expect(dialogNow("Keyboard shortcuts")?.classList.contains("show") ?? false).toBe(false);
    press("?");
    const help = await dialog("Keyboard shortcuts");
    expect(help.textContent).toContain("Open the commands and views");
    expect([...help.querySelectorAll("kbd")].map((key) => key.textContent)).toEqual([
      "Ctrl",
      "K",
      "?",
    ]);
  });
});

describe("the notices", () => {
  it("says the connection is gone and asks /health until it answers, then loads again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper } = await mountApp("/");
    let up = false;
    let sessions = 0;
    server.use(
      http.get("/api/v1/session", () => {
        sessions++;
        return up ? HttpResponse.json(SESSION) : HttpResponse.error();
      }),
      http.get("/health", () => (up ? new HttpResponse("healthy\n") : HttpResponse.error())),
    );
    await vi.advanceTimersByTimeAsync(2_500);
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("No connection to the program – reconnecting …"),
    );
    up = true;
    const before = sessions;
    await vi.advanceTimersByTimeAsync(FIRST_TRY * 2 + 100);
    await vi.waitFor(() => expect(wrapper.text()).not.toContain("reconnecting"));
    expect(sessions).toBeGreaterThan(before);
  });

  it("says the program recovers with the request ID while the steward gives up, and loads again after", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper } = await mountApp("/");
    let up = false;
    // The steward gives up on every call alike while no worker answers; once one does, the calls
    // go on to their usual answers.
    server.use(
      http.all("/api/v1/*", () =>
        up
          ? undefined
          : HttpResponse.json(
              { type: "urn:aquarium:recovering", status: 503, request_id: "0123456789abcdef" },
              {
                status: 503,
                headers: {
                  "Content-Type": "application/problem+json",
                  "X-Request-Id": "0123456789abcdef",
                  "Retry-After": "5",
                },
              },
            ),
      ),
    );
    await vi.advanceTimersByTimeAsync(2_500);
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain(
        "The program is recovering just now – the app tries again by itself",
      ),
    );
    expect(wrapper.text()).toContain("Request ID 0123456789abcdef");
    up = true;
    await vi.advanceTimersByTimeAsync(FIRST_TRY * 2 + 100);
    await vi.waitFor(() => expect(wrapper.text()).not.toContain("recovering"));
  });

  it("asks /health once at a time, also when the browser says it is online again meanwhile", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper } = await mountApp("/");
    let checks = 0;
    let answer: (response: Response) => void = () => undefined;
    server.use(
      http.get("/api/v1/session", () => HttpResponse.error()),
      http.get("/health", () => {
        checks++;
        return new Promise<Response>((resolve) => {
          answer = resolve;
        });
      }),
    );
    await vi.advanceTimersByTimeAsync(2_500);
    await vi.waitFor(() => expect(wrapper.text()).toContain("reconnecting"));
    await vi.advanceTimersByTimeAsync(FIRST_TRY + 100);
    await vi.waitFor(() => expect(checks).toBe(1));
    window.dispatchEvent(new Event("online"));
    window.dispatchEvent(new Event("online"));
    await flushPromises();
    expect(checks).toBe(1);
    answer(HttpResponse.error());
    await vi.advanceTimersByTimeAsync(FIRST_TRY * 2 + 100);
    expect(checks).toBe(2);
    answer(HttpResponse.error()); // the call ends within its test (tests/setup.ts)
  });

  it("asks no more once the app is gone, also when a check was under way", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { wrapper } = await mountApp("/");
    let checks = 0;
    let answer: (response: Response) => void = () => undefined;
    server.use(
      http.get("/api/v1/session", () => HttpResponse.error()),
      http.get("/health", () => {
        checks++;
        return new Promise<Response>((resolve) => {
          answer = resolve;
        });
      }),
    );
    await vi.advanceTimersByTimeAsync(2_500);
    await vi.waitFor(() => expect(wrapper.text()).toContain("reconnecting"));
    await vi.advanceTimersByTimeAsync(FIRST_TRY + 100);
    await vi.waitFor(() => expect(checks).toBe(1));
    unmountAll();
    answer(HttpResponse.error());
    await vi.advanceTimersByTimeAsync(FIRST_TRY * 4 + 100);
    expect(checks).toBe(1);
  });

  it("says a backup is being restored while the program answers 503, then loads again by itself", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let restoring = true;
    const busy = () =>
      HttpResponse.json(
        {
          schema_version: 1,
          error: { message: "restore", exit_code: 7, error_id: null, argument: null },
        },
        { status: 503, headers: { "Retry-After": "5" } },
      );
    server.use(
      http.get("/api/v1/session", () => (restoring ? busy() : HttpResponse.json(SESSION))),
      http.get("/api/v1/texts", () => (restoring ? busy() : HttpResponse.json(TEXTS))),
    );
    const { wrapper } = await mountApp("/");
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain(
        "A backup is being restored – the app comes back by itself …",
      ),
    );
    expect(wrapper.find("nav").exists()).toBe(false);
    restoring = false;
    await vi.advanceTimersByTimeAsync(FIRST_TRY * 2 + 100);
    await vi.waitFor(() => expect(wrapper.find("nav").exists()).toBe(true));
    expect(wrapper.text()).not.toContain("A backup is being restored");
  });

  // aquarium:begin language de
  it("says it in the language of the texts it saw last, before any text is loaded", async () => {
    localStorage.setItem("aquarium.language", "de");
    server.use(
      http.get("/api/v1/session", () => HttpResponse.error()),
      http.get("/api/v1/texts", () => HttpResponse.error()),
      http.get("/health", () => HttpResponse.error()),
    );
    const { wrapper } = await mountApp("/");
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("Keine Verbindung zum Programm – verbinde neu …"),
    );
    expect(wrapper.find("nav").exists()).toBe(false);
  });
  // aquarium:end language de

  it("offers to reload once the program runs a new version, and reloads only on the click", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let version = "1.2.3";
    server.use(
      http.get("/api/v1/session", () =>
        HttpResponse.json({ ...SESSION, program: { ...SESSION.program, version } }),
      ),
    );
    const { wrapper } = await mountApp("/");
    const reload = vi.fn();
    useUpdates().reloadWith(reload);
    await vi.waitFor(() => expect(wrapper.text()).toContain("Version 1.2.3"));
    expect(wrapper.text()).not.toContain("A new version");
    version = "1.3.0";
    await vi.advanceTimersByTimeAsync(2_500);
    await vi.waitFor(() =>
      expect(wrapper.text()).toContain("A new version of the program is running."),
    );
    expect(reload).not.toHaveBeenCalled();
    const button = wrapper.findAll("button").find((found) => found.text() === "Reload");
    await button?.trigger("click");
    expect(reload).toHaveBeenCalledOnce();
  });
});
