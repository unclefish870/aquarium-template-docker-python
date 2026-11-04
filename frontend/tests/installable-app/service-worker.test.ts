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
    expect(workbox.navigateFallback).toBeUndefined();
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
  });

  it("waits for one that is still installing", async () => {
    container();
    const reload = vi.fn();
    const installing = worker("installing");
    const found = registration({ installing });
    const done = takeOver(found as unknown as ServiceWorkerRegistration, reload);
    await Promise.resolve();
    expect(installing.postMessage).not.toHaveBeenCalled();
    installing.state = "installed";
    found.settle(installing);
    installing.dispatchEvent(new Event("statechange"));
    await done;
    expect(installing.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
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
