// The block installable-app (UI-05): what the service worker keeps and what never, the tags of the app's page, how a
// new version takes over only when the user reloads, and how a click on a notification it showed opens what the
// notification is about.
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createPinia, setActivePinia } from "pinia";
import type { IndexHtmlTransformHook, ResolvedConfig } from "vite";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Router } from "vue-router";
import {
  belowScope,
  clickListener,
  type NotificationClick,
  notificationClicks,
  openFromNotification,
  pageTags,
  serviceWorker,
  type WindowOfApp,
} from "../../build/installable-app.ts";
import { forgetBasePath } from "../../src/api/base";
import { useUpdates } from "../../src/app/updates";
import {
  openNamed,
  registerServiceWorker,
  takeOver,
} from "../../src/installable-app/service-worker";

// workbox-window's Workbox, as the app registers through it: the address, the scope, the events it listens to.
const registered = vi.hoisted(() => {
  type Listener = (event: { isUpdate?: boolean; isExternal?: boolean }) => void;
  class FakeWorkbox {
    readonly listeners = new Map<string, Listener[]>();
    found: unknown = undefined;
    immediate: boolean | undefined;
    constructor(
      readonly url: string,
      readonly options: { scope: string },
    ) {
      registered.workbox = this;
    }
    addEventListener(name: string, listener: Listener): void {
      this.listeners.set(name, [...(this.listeners.get(name) ?? []), listener]);
    }
    emit(name: string, event: { isUpdate?: boolean; isExternal?: boolean } = {}): void {
      for (const listener of this.listeners.get(name) ?? []) {
        listener(event);
      }
    }
    async register(options: { immediate: boolean }): Promise<unknown> {
      this.immediate = options.immediate;
      return this.found;
    }
  }
  const registered = { workbox: undefined as FakeWorkbox | undefined, FakeWorkbox };
  return registered;
});
vi.mock("workbox-window", () => ({ Workbox: registered.FakeWorkbox }));

const UI_JSON = resolve(import.meta.dirname, "../../../config/frontend/ui.json");

/** The app's router, as far as the page uses it for the service worker: its base path, and where it goes. */
function router(base = "/app") {
  const push = vi.fn(async () => undefined);
  // createWebHistory writes its base before every address, as createHref does here.
  const history = { createHref: (location: string) => `${base}${location}` };
  return { router: { options: { history }, push } as unknown as Router, push };
}

afterEach(() => {
  vi.unstubAllGlobals();
  registered.workbox = undefined;
  document.head.innerHTML = "";
  forgetBasePath();
});

describe("the service worker", () => {
  const options = serviceWorker("../static/build/vue/", "/app/");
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
    expect(page?.urlPattern).toBe(belowScope);
    for (const base of ["", "/aquarium"]) {
      // in the worker, its scope is the app's address below the base path (SEC-07)
      vi.stubGlobal("self", { registration: { scope: `https://nas.local:8080${base}/app/` } });
      const fallback = (path: string) =>
        belowScope({ url: new URL(`https://nas.local:8080${base}${path}`) });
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
    }
    expect(workbox.globIgnores).toContain("pages-*.js");
    // the build relative to the worker at /app/sw.js, below any base path
    expect(workbox.modifyURLPrefix).toEqual({ "": "../static/build/vue/" });
  });
});

const SCOPE = "https://nas.local:8080/aquarium/app/";

/** A window of the browser at this address, as the service worker sees it. */
function windowAt(url: string) {
  return {
    url,
    focus: vi.fn(async () => undefined),
    postMessage: vi.fn(),
  } satisfies WindowOfApp;
}

/** The service worker's globals with these windows open, and a click on a notification naming `data`. */
function clicked(windows: WindowOfApp[], data: unknown) {
  const openWindow = vi.fn<(url: string) => Promise<null>>(async () => null);
  const matchAll = vi.fn<(options: object) => Promise<WindowOfApp[]>>(async () => windows);
  const globals = { registration: { scope: SCOPE }, clients: { matchAll, openWindow } };
  const done: Promise<unknown>[] = [];
  const close = vi.fn();
  const event: NotificationClick = {
    notification: { data, close },
    waitUntil: (promise) => {
      done.push(promise);
    },
  };
  return { globals, event, done, close, openWindow, matchAll };
}

describe("a click on a notification the service worker showed", () => {
  it("brings a window of the app forward, which opens the address the notification names", async () => {
    const elsewhere = windowAt("https://nas.local:8080/other/");
    const app = windowAt(`${SCOPE}events`);
    const click = clicked([elsewhere, app], { url: `${SCOPE}jobs/7` });
    vi.stubGlobal("self", click.globals);
    openFromNotification(click.event);
    expect(click.close).toHaveBeenCalledOnce();
    await Promise.all(click.done);
    expect(click.matchAll).toHaveBeenCalledWith({ type: "window", includeUncontrolled: true });
    expect(app.postMessage).toHaveBeenCalledWith({ type: "OPEN", url: `${SCOPE}jobs/7` });
    expect(app.focus).toHaveBeenCalledOnce();
    expect(elsewhere.postMessage).not.toHaveBeenCalled();
    expect(elsewhere.focus).not.toHaveBeenCalled();
    expect(click.openWindow).not.toHaveBeenCalled();
  });

  it("opens a new window there without a window of the app", async () => {
    const click = clicked([windowAt("https://nas.local:8080/login")], { url: `${SCOPE}jobs/7` });
    vi.stubGlobal("self", click.globals);
    openFromNotification(click.event);
    await Promise.all(click.done);
    expect(click.openWindow).toHaveBeenCalledWith(`${SCOPE}jobs/7`);
  });

  it("opens the app's start for an address outside its scope, or none", async () => {
    for (const data of [{ url: "https://elsewhere.example/app/" }, { url: 7 }, null, undefined]) {
      const click = clicked([], data);
      vi.stubGlobal("self", click.globals);
      openFromNotification(click.event);
      await Promise.all(click.done);
      expect(click.openWindow, JSON.stringify(data)).toHaveBeenCalledWith(SCOPE);
    }
  });

  it("is added to the end of the worker vite-plugin-pwa wrote, and works there on its own", async () => {
    const root = await mkdtemp(join(tmpdir(), "installable-app-"));
    try {
      const plugin = notificationClicks();
      expect(plugin.apply).toBe("build");
      const configResolved = plugin.configResolved as (config: ResolvedConfig) => void;
      configResolved({ root, build: { outDir: "out" } } as ResolvedConfig);
      const closed = plugin.closeBundle as {
        sequential: boolean;
        order: string;
        handler: (error?: Error) => Promise<void>;
      };
      // After vite-plugin-pwa's own, which writes the worker and runs one after the other as well.
      expect([closed.sequential, closed.order]).toEqual([true, "post"]);
      await mkdir(join(root, "out"));
      const worker = join(root, "out", "sw.js");
      await writeFile(worker, "self.precached = [];", "utf8");
      await closed.handler(new Error("the build failed")); // the worker of a failed build stays as it is
      expect(await readFile(worker, "utf8")).toBe("self.precached = [];");
      await closed.handler();
      const written = await readFile(worker, "utf8");
      expect(written).toBe(`self.precached = [];${clickListener()}`);
      // The code as the worker runs it, without this module: only its own globals.
      const listeners = new Map<string, (event: NotificationClick) => void>();
      const app = windowAt(SCOPE);
      const click = clicked([app], { url: `${SCOPE}jobs/7` });
      const globals = {
        ...click.globals,
        addEventListener: (name: string, listener: (event: NotificationClick) => void) => {
          listeners.set(name, listener);
        },
      };
      new Function("self", written)(globals);
      listeners.get("notificationclick")?.(click.event);
      await Promise.all(click.done);
      expect(app.postMessage).toHaveBeenCalledWith({ type: "OPEN", url: `${SCOPE}jobs/7` });
      expect(app.focus).toHaveBeenCalledOnce();
    } finally {
      await rm(root, { recursive: true, force: true });
    }
  });
});

describe("a window of the app", () => {
  const ORIGIN = window.location.origin;

  it("opens with its router the address the service worker names, without loading anew", () => {
    setActivePinia(createPinia());
    const events = new EventTarget();
    vi.stubGlobal("navigator", { serviceWorker: events });
    vi.stubGlobal("isSecureContext", true);
    const { router: app, push } = router();
    registerServiceWorker(app);
    events.dispatchEvent(
      new MessageEvent("message", { data: { type: "OPEN", url: `${ORIGIN}/app/jobs/7` } }),
    );
    expect(push).toHaveBeenCalledWith("/jobs/7");
  });

  it("finds the address below the base path, with its query and fragment", () => {
    const { router: app, push } = router("/aquarium/app");
    openNamed(app, { type: "OPEN", url: `${ORIGIN}/aquarium/app/jobs/7?tab=log#end` });
    openNamed(app, { type: "OPEN", url: `${ORIGIN}/aquarium/app/` });
    expect(push.mock.calls).toEqual([["/jobs/7?tab=log#end"], ["/"]]);
  });

  it("leaves any other message, and an address outside the app", () => {
    const { router: app, push } = router("/aquarium/app");
    for (const message of [
      { type: "SKIP_WAITING" },
      { type: "OPEN" },
      { type: "OPEN", url: 7 },
      { type: "OPEN", url: "https://elsewhere.example/aquarium/app/jobs/7" },
      { type: "OPEN", url: `${ORIGIN}/aquarium/apps/7` },
      { type: "OPEN", url: `${ORIGIN}/login` },
      null,
      "OPEN",
    ]) {
      openNamed(app, message);
    }
    expect(push).not.toHaveBeenCalled();
  });
});

describe("the app's page", () => {
  it("links the manifest and the home screen icon, with the frame's color in light and dark", () => {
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
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    registerServiceWorker(router().router);
    const updates = useUpdates();
    registered.workbox?.emit("waiting");
    updates.available = false; // as if the user had not seen it yet
    registered.workbox?.emit("controlling", { isUpdate: true });
    expect(updates.available).toBe(true);
    expect(reload).not.toHaveBeenCalled();
  });

  it("offers the reload for a new version another tab installed", () => {
    setActivePinia(createPinia());
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    vi.stubGlobal("isSecureContext", true);
    registerServiceWorker(router().router);
    const updates = useUpdates();
    registered.workbox?.emit("installed", { isExternal: false });
    expect(updates.available).toBe(false);
    registered.workbox?.emit("installed", { isExternal: true });
    expect(updates.available).toBe(true);
  });
});

describe("the registration", () => {
  it("happens only where the browser allows a service worker: with one, in a secure context", () => {
    setActivePinia(createPinia());
    vi.stubGlobal("isSecureContext", false);
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    registerServiceWorker(router().router);
    expect(registered.workbox).toBeUndefined();
    vi.stubGlobal("isSecureContext", true);
    vi.stubGlobal("navigator", {});
    registerServiceWorker(router().router);
    expect(registered.workbox).toBeUndefined();
  });

  it("is at /app/sw.js with the scope /app/, below the base path the page names (SEC-07)", () => {
    setActivePinia(createPinia());
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    vi.stubGlobal("isSecureContext", true);
    registerServiceWorker(router().router);
    expect([registered.workbox?.url, registered.workbox?.options.scope]).toEqual([
      "/app/sw.js",
      "/app/",
    ]);
    forgetBasePath();
    document.head.insertAdjacentHTML(
      "beforeend",
      '<meta name="aquarium-base" content="/aquarium/">',
    );
    registerServiceWorker(router().router);
    expect([registered.workbox?.url, registered.workbox?.options.scope]).toEqual([
      "/aquarium/app/sw.js",
      "/aquarium/app/",
    ]);
  });

  it("registers at once, offers a new version, and reloads through the registration it got", async () => {
    setActivePinia(createPinia());
    vi.stubGlobal("navigator", { serviceWorker: new EventTarget() });
    vi.stubGlobal("isSecureContext", true);
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    const found = registration();
    const original = registered.FakeWorkbox.prototype.register;
    registered.FakeWorkbox.prototype.register = async function (
      this: { immediate?: boolean },
      options,
    ) {
      this.immediate = options.immediate;
      return found;
    };
    try {
      registerServiceWorker(router().router);
    } finally {
      registered.FakeWorkbox.prototype.register = original;
    }
    const updates = useUpdates();
    expect(registered.workbox?.immediate).toBe(true);
    registered.workbox?.emit("waiting");
    expect(updates.available).toBe(true);
    await Promise.resolve(); // the registration arrives
    await updates.reload();
    expect(found.update).toHaveBeenCalledOnce();
    expect(reload).toHaveBeenCalledOnce();
  });
});
