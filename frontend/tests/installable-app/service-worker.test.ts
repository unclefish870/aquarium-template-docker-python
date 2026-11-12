// The block installable-app (UI-05): what the service worker keeps and what never, the tags of the app's page, and
// how a new version takes over only when the user reloads.
import { resolve } from "node:path";
import type { RegisterSWOptions } from "virtual:pwa-register";
import { createPinia, setActivePinia } from "pinia";
import type { IndexHtmlTransformHook } from "vite";
import { afterEach, describe, expect, it, vi } from "vitest";
import { pageTags, serviceWorker } from "../../build/installable-app.ts";
import { useUpdates } from "../../src/app/updates";
import { registerServiceWorker, takeOver } from "../../src/installable-app/service-worker";

const registered = vi.hoisted(() => ({ options: undefined as RegisterSWOptions | undefined }));
vi.mock("virtual:pwa-register", () => ({
  registerSW: (options: RegisterSWOptions) => {
    registered.options = options;
    return async () => undefined;
  },
}));

const UI_JSON = resolve(import.meta.dirname, "../../../config/frontend/ui.json");

afterEach(() => {
  vi.unstubAllGlobals();
  registered.options = undefined;
});

describe("the service worker", () => {
  const options = serviceWorker("/static/build/vue/", "/app/");
  const workbox = options?.workbox ?? {};

  it("waits for the user, at /app/sw.js with the scope /app/", () => {
    expect(options?.registerType).toBe("prompt");
    expect(options?.injectRegister).toBe(false);
    expect([options?.buildBase, options?.filename, options?.scope]).toEqual([
      "/app/",
      "sw.js",
      "/app/",
    ]);
    expect(workbox.skipWaiting).toBe(false);
    expect(options?.manifest).toBe(false);
  });

  it("keeps only the app's shell, the page from the server first, nothing else", () => {
    // Null, not left out: vite-plugin-pwa fills in index.html, which is not kept, and the worker fails at its start.
    expect(workbox.navigateFallback).toBeNull();
    expect(workbox.globPatterns).toEqual(["**/*.{js,css,svg}"]);
    expect(workbox.runtimeCaching).toHaveLength(1);
    const [page] = workbox.runtimeCaching ?? [];
    expect(page?.handler).toBe("NetworkFirst");
    expect(page?.options?.cacheableResponse).toEqual({ statuses: [200] });
    const pattern = page?.urlPattern as RegExp;
    const fallback = (path: string) => pattern.test(`https://nas.local:8080${path}`);
    expect(fallback("/app/")).toBe(true);
    expect(fallback("/app/events")).toBe(true);
    for (const never of [
      "/api/v1/session",
      "/login",
      "/logout",
      "/health",
      "/llms.txt",
      "/setup",
      "/status",
    ]) {
      expect(fallback(never), never).toBe(false);
    }
    expect(workbox.globIgnores).toContain("pages-*.js");
    expect(workbox.modifyURLPrefix).toEqual({ "": "/static/build/vue/" });
  });
});

describe("the app's page", () => {
  it("links the manifest and the home screen icon, with the frame's colour in light and dark", () => {
    const transform = pageTags(UI_JSON).transformIndexHtml as IndexHtmlTransformHook;
    const tags = transform.call(undefined as never, "", undefined as never);
    expect(tags).toEqual([
      { tag: "link", attrs: { rel: "manifest", href: "/manifest.webmanifest" }, injectTo: "head" },
      {
        tag: "link",
        attrs: { rel: "apple-touch-icon", href: "/app-icons/apple-touch-icon.png" },
        injectTo: "head",
      },
      {
        tag: "meta",
        attrs: { name: "theme-color", content: "#fafafa", media: "(prefers-color-scheme: light)" },
        injectTo: "head",
      },
      {
        tag: "meta",
        attrs: { name: "theme-color", content: "#171717", media: "(prefers-color-scheme: dark)" },
        injectTo: "head",
      },
    ]);
  });
});

/** A registration as the browser has it, with a new worker installing or waiting. */
function registration(found: { installing?: ServiceWorker; waiting?: ServiceWorker } = {}) {
  const state = { installing: found.installing ?? null, waiting: found.waiting ?? null };
  return {
    get installing() {
      return state.installing;
    },
    get waiting() {
      return state.waiting;
    },
    update: vi.fn(async () => undefined),
    settle(worker: ServiceWorker) {
      state.installing = null;
      state.waiting = worker;
    },
  };
}

function worker(initial: ServiceWorkerState) {
  const target = new EventTarget();
  const fake = Object.assign(target, { state: initial, postMessage: vi.fn() });
  return fake as unknown as ServiceWorker & {
    state: ServiceWorkerState;
    postMessage: ReturnType<typeof vi.fn>;
  };
}

function container() {
  const events = new EventTarget();
  vi.stubGlobal("navigator", { serviceWorker: events });
  return events;
}

describe("a new version", () => {
  it("only reloads without a service worker, or when there is no newer one", async () => {
    const reload = vi.fn();
    await takeOver(undefined, reload);
    expect(reload).toHaveBeenCalledOnce();
    const none = registration();
    await takeOver(none as unknown as ServiceWorkerRegistration, reload);
    expect(none.update).toHaveBeenCalledOnce();
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it("lets the waiting one take over and reloads once it controls the page", async () => {
    const events = container();
    const reload = vi.fn();
    const waiting = worker("installed");
    await takeOver(registration({ waiting }) as unknown as ServiceWorkerRegistration, reload);
    expect(waiting.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
    expect(reload).not.toHaveBeenCalled();
    events.dispatchEvent(new Event("controllerchange"));
    expect(reload).toHaveBeenCalledOnce();
    events.dispatchEvent(new Event("controllerchange")); // a later takeover, say from another tab
    expect(reload).toHaveBeenCalledOnce();
  });

  it("leaves the update out when one waits already, and goes on when the update fails", async () => {
    container();
    const reload = vi.fn();
    const waiting = worker("installed");
    const found = registration({ waiting });
    await takeOver(found as unknown as ServiceWorkerRegistration, reload);
    expect(found.update).not.toHaveBeenCalled();
    const failing = registration();
    failing.update.mockRejectedValueOnce(new TypeError("offline"));
    await takeOver(failing as unknown as ServiceWorkerRegistration, reload);
    expect(reload).toHaveBeenCalledOnce();
  });

  it("does not wait for one that finished installing before it was asked", async () => {
    container();
    const reload = vi.fn();
    const installing = worker("installed");
    const found = registration({ installing });
    await takeOver(found as unknown as ServiceWorkerRegistration, reload);
    expect(reload).toHaveBeenCalledOnce();
    expect(installing.postMessage).not.toHaveBeenCalled();
  });

  it("waits for one that is still installing", async () => {
    container();
    const reload = vi.fn();
    const installing = worker("installing");
    const found = registration({ installing });
    const listens = vi.spyOn(installing, "addEventListener");
    let finished = false;
    const done = takeOver(found as unknown as ServiceWorkerRegistration, reload).then(() => {
      finished = true;
    });
    // Only once it listens does the worker go on: before, there would be nothing to wait for.
    await vi.waitFor(() =>
      expect(listens).toHaveBeenCalledWith("statechange", expect.any(Function)),
    );
    installing.dispatchEvent(new Event("statechange")); // still installing: it keeps waiting
    await Promise.resolve();
    expect(finished).toBe(false);
    expect(installing.postMessage).not.toHaveBeenCalled();
    installing.state = "installed";
    found.settle(installing);
    installing.dispatchEvent(new Event("statechange"));
    await done;
    expect(installing.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
    expect(reload).not.toHaveBeenCalled();
  });
});

describe("another tab", () => {
  it("letting the new version take over only offers the reload here, never reloads by itself", () => {
    setActivePinia(createPinia());
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    vi.stubGlobal("isSecureContext", true);
    registerServiceWorker();
    const updates = useUpdates();
    // vite-plugin-pwa reloads the page itself on a takeover unless it is given onNeedReload.
    expect(registered.options?.onNeedReload).toBeTypeOf("function");
    registered.options?.onNeedReload?.();
    expect(updates.available).toBe(true);
  });
});

describe("the registration", () => {
  it("happens only where the browser allows a service worker: with one, in a secure context", () => {
    setActivePinia(createPinia());
    vi.stubGlobal("isSecureContext", false);
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    registerServiceWorker();
    expect(registered.options).toBeUndefined();
    vi.stubGlobal("isSecureContext", true);
    vi.stubGlobal("navigator", {});
    registerServiceWorker();
    expect(registered.options).toBeUndefined();
  });

  it("registers at once, offers a new version, and reloads through the registration it got", async () => {
    setActivePinia(createPinia());
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    vi.stubGlobal("isSecureContext", true);
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    registerServiceWorker();
    const updates = useUpdates();
    expect(registered.options?.immediate).toBe(true);
    registered.options?.onNeedRefresh?.();
    expect(updates.available).toBe(true);
    const found = registration();
    registered.options?.onRegisteredSW?.(
      "/app/sw.js",
      found as unknown as ServiceWorkerRegistration,
    );
    await updates.reload();
    expect(found.update).toHaveBeenCalledOnce();
    expect(reload).toHaveBeenCalledOnce();
  });
});
