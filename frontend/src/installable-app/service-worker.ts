// The service worker of the block installable-app (UI-05), written by vite-plugin-pwa (build/installable-app.ts).
// Browsers allow one only in a secure context (HTTPS or localhost); over plain HTTP the app runs without it. A new
// version waits until the user reloads through the app's notice: then it takes over and the page loads again. When
// the program runs a new version before the browser saw the new service worker, the reload fetches it first.
import { registerSW } from "virtual:pwa-register";
import { useUpdates } from "../app/updates";

/** Registers the service worker and hands the notice of a new version the way to reload. */
export function registerServiceWorker(): void {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) {
    return;
  }
  const updates = useUpdates();
  let registration: ServiceWorkerRegistration | undefined;
  registerSW({
    immediate: true,
    onNeedRefresh: () => updates.offer(),
    // Another tab let the new version take over: this page still runs the old one and offers the reload as well.
    // Without this, vite-plugin-pwa would reload it at once and lose what was typed there.
    onNeedReload: () => updates.offer(),
    onRegisteredSW: (_address, found) => {
      registration = found;
    },
  });
  updates.reloadWith(() => takeOver(registration));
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
