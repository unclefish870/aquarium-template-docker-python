// The service worker of the block installable-app (UI-05), written by vite-plugin-pwa (build/installable-app.ts).
// Browsers allow one only in a secure context (HTTPS or localhost); over plain HTTP the app runs without it. A new
// version waits until the user reloads through the app's notice: then it takes over and the page loads again. When
// the program runs a new version before the browser saw the new service worker, the reload fetches it first. The app
// registers it with workbox-window at /app/sw.js below the program's base path (base.ts, SEC-07), as
// vite-plugin-pwa's own `virtual:pwa-register` would, which names the address when it is built. A click on a
// notification the service worker showed brings a window of the app forward and names the address it is about; the
// app goes there with its router, without loading the page anew.
import type { Router } from "vue-router";
import { Workbox } from "workbox-window";
import { address, PAGES } from "../api/base";
import { useUpdates } from "../app/updates";

/** Registers the service worker, opens what it names, and hands the notice of a new version the way to reload. */
export function registerServiceWorker(router: Router): void {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) {
    return;
  }
  navigator.serviceWorker.addEventListener("message", (event) => openNamed(router, event.data));
  const updates = useUpdates();
  const workbox = new Workbox(address(`${PAGES.app}sw.js`), { scope: address(PAGES.app) });
  let registration: ServiceWorkerRegistration | undefined;
  let offered = false;
  const offer = (): void => {
    if (!offered) {
      offered = true;
      // Another tab let the new version take over: this page still runs the old one and offers the reload as well,
      // so that nothing typed here is lost.
      workbox.addEventListener("controlling", (event) => {
        if (event.isUpdate) {
          updates.offer();
        }
      });
    }
    updates.offer();
  };
  workbox.addEventListener("waiting", offer);
  // A new version another tab installed while this one waited for nothing.
  workbox.addEventListener("installed", (event) => {
    if (event.isUpdate === undefined && event.isExternal) {
      offer();
    }
  });
  workbox.register({ immediate: true }).then(
    (found) => {
      registration = found;
    },
    () => undefined, // without a service worker the app runs all the same
  );
  updates.reloadWith(() => takeOver(registration));
}

/**
 * Opens the address of the app the service worker names after a click on a notification (build/installable-app.ts,
 * openFromNotification) with the router; it leaves any other message, and an address outside the app.
 */
export function openNamed(router: Router, message: unknown): void {
  const { type, url } = (message ?? {}) as { type?: unknown; url?: unknown };
  if (type !== "OPEN" || typeof url !== "string") {
    return;
  }
  const named = new URL(url, window.location.href);
  // The app's base, such as `/app`: what the history writes before the root, without its slash.
  const base = router.options.history.createHref("/").replace(/\/$/, "");
  if (named.origin === window.location.origin && named.pathname.startsWith(`${base}/`)) {
    void router.push(`${named.pathname.slice(base.length)}${named.search}${named.hash}`);
  }
}

/** Lets the newest service worker take over and loads the page again; without a new one it only reloads. */
export async function takeOver(
  registration: ServiceWorkerRegistration | undefined,
  reload: () => void = () => window.location.reload(),
): Promise<void> {
  if (registration !== undefined && registration.waiting === null) {
    await registration.update().catch(() => undefined);
    const installing = registration.installing;
    if (installing !== null) {
      await settled(installing);
    }
  }
  const waiting = registration?.waiting ?? null;
  if (waiting === null) {
    reload();
    return;
  }
  navigator.serviceWorker.addEventListener("controllerchange", reload, { once: true });
  waiting.postMessage({ type: "SKIP_WAITING" });
}

function settled(worker: ServiceWorker): Promise<void> {
  return new Promise((resolve) => {
    if (worker.state !== "installing") {
      resolve();
      return;
    }
    worker.addEventListener("statechange", () => {
      if (worker.state !== "installing") {
        resolve();
      }
    });
  });
}
