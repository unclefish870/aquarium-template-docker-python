// The installable app (block installable-app, UI-05): the service worker that vite-plugin-pwa writes with Workbox,
// and the tags of the app's page that let a browser install it.
//
// The service worker keeps only the app's shell: the hashed files of the build, and the page from the server. Every
// address below /app/ that the browser opens asks the server first, so that the page comes with this answer's
// content security policy and the nonce it names (CodeMirror's style element needs it); without a connection the
// service worker gives the page it kept last, whose policy and nonce still belong together, and the app then says
// that the program cannot be reached. The API, the sign-in, the error pages, /health and /llms.txt are never kept
// and always go to the network. A new build is a new service worker, which waits until the user reloads through the
// app's notice (`registerType: "prompt"`). The app registers it itself as /app/sw.js with the scope /app/, below the
// base path of a reverse proxy (src/installable-app/service-worker.ts, SEC-07); Django serves the built file there
// (vue_app_views.py), the manifest and the icons on addresses of their own (public_files.py). Nothing in it names a
// path of the host: it finds the build relative to itself, and its scope is where it was registered. A click on a
// notification the app showed through it (Chrome on Android refuses the page its own) opens what the notification is
// about in a window of the app (openFromNotification).
import { appendFile } from "node:fs/promises";
import { resolve } from "node:path";
import type { Plugin } from "vite";
import { VitePWA } from "vite-plugin-pwa";
import { readTokens } from "./tokens.ts";

// Addresses Django serves for the block (src/app/entrypoints/web/urls.py).
const MANIFEST = "/manifest.webmanifest";
const TOUCH_ICON = "/app-icons/apple-touch-icon.png";
// The service worker's file in the build; Django serves it as /app/sw.js.
const WORKER = "sw.js";

/**
 * build: where the service worker finds the build, relative to itself; app: the app's address, the service worker's
 * scope; uiJson: the tokens, for the color of the browser's frame in light and dark.
 */
export function installableApp(build: string, app: string, uiJson: string): Plugin[] {
  return [...VitePWA(serviceWorker(build, app)), notificationClicks(), pageTags(uiJson)];
}

/** A page below the service worker's scope: the app's, wherever the base path put it. */
export function belowScope({ url }: { url: URL }): boolean {
  return url.href.startsWith(
    (self as unknown as { registration: { scope: string } }).registration.scope,
  );
}

/** What openFromNotification uses of its event: the types of a service worker are not this file's. */
export interface NotificationClick {
  readonly notification: { readonly data: unknown; close(): void };
  waitUntil(done: Promise<unknown>): void;
}

/** A window of the browser, as the service worker sees it. */
export interface WindowOfApp {
  readonly url: string;
  focus(): Promise<unknown>;
  postMessage(message: unknown): void;
}

/** What openFromNotification uses of the service worker's globals. */
interface WorkerGlobals {
  readonly registration: { readonly scope: string };
  readonly clients: {
    matchAll(options: {
      type: "window";
      includeUncontrolled: boolean;
    }): Promise<readonly WindowOfApp[]>;
    openWindow(url: string): Promise<unknown>;
  };
}

/**
 * A click on a notification the app showed through the service worker: the notification closes, and the address it
 * names in `data.url` opens in a window of the app, which comes forward and goes there without loading anew
 * (src/installable-app/service-worker.ts), or in a new window when none is open. An address outside the scope opens
 * the app's start. Serialized into the worker like belowScope: it uses only its event and the worker's globals.
 */
export function openFromNotification(event: NotificationClick): void {
  event.notification.close();
  const worker = self as unknown as WorkerGlobals;
  const scope = worker.registration.scope;
  const named = (event.notification.data as { url?: unknown } | null | undefined)?.url;
  const url = typeof named === "string" && named.startsWith(scope) ? named : scope;
  event.waitUntil(
    worker.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      const open = windows.find((client) => client.url.startsWith(scope));
      if (open === undefined) {
        return worker.clients.openWindow(url);
      }
      open.postMessage({ type: "OPEN", url });
      return open.focus();
    }),
  );
}

/** The service worker's listener for a click on a notification, as code for its end. */
export function clickListener(): string {
  return `\nself.addEventListener("notificationclick", ${openFromNotification.toString()});\n`;
}

/**
 * Adds the listener of openFromNotification to the service worker vite-plugin-pwa wrote, which Workbox's generateSW
 * leaves no place for: after it, as both run one after the other (`sequential`) and this one last (`order: "post"`).
 */
export function notificationClicks(): Plugin {
  let worker = "";
  return {
    name: "aquarium-notification-clicks",
    apply: "build",
    configResolved(config) {
      worker = resolve(config.root, config.build.outDir, WORKER);
    },
    closeBundle: {
      sequential: true,
      order: "post",
      async handler(error?: Error) {
        if (error === undefined) {
          await appendFile(worker, clickListener(), "utf8");
        }
      },
    },
  };
}

export function serviceWorker(build: string, app: string): Parameters<typeof VitePWA>[0] {
  return {
    strategies: "generateSW",
    registerType: "prompt",
    // Registered by the app itself (src/installable-app/service-worker.ts), only in a secure context.
    injectRegister: false,
    // Django writes the manifest: the program's name, its texts in the program's language, its colors.
    manifest: false,
    includeManifestIcons: false,
    filename: WORKER,
    buildBase: app,
    scope: app,
    // The dev server runs without a service worker: its files change with every save.
    devOptions: { enabled: false },
    workbox: {
      // Not index.html: the page comes from Django, with its nonce (below).
      globPatterns: ["**/*.{js,css,svg}"],
      globIgnores: [
        // The Django pages' script: those pages always come from the server.
        "pages-*.js",
        // The workbench and its development packages, only in a build of the dev container (UI-12): never offline.
        "workbench-*",
        "WorkbenchView-*",
        "vendor~WorkbenchView-*",
        // aquarium:begin block external-access
        // Swagger UI, 1.5 MB that only the API page loads, with the images of its stylesheet (data-urls.ts names
        // them after it); it comes from the network then.
        "swagger-*",
        // aquarium:end block external-access
      ],
      // The build lies apart from the service worker at /app/sw.js: its addresses relative to the worker.
      modifyURLPrefix: { "": build },
      // No page of the build answers a navigation: vite-plugin-pwa would name index.html, which is not kept, and
      // the worker would fail at its start. The app's page comes through the rule below.
      navigateFallback: null,
      runtimeCaching: [
        {
          // Serialized into the worker, where `self` is the worker and its scope the app's address.
          urlPattern: belowScope,
          handler: "NetworkFirst",
          options: {
            cacheName: "app-page",
            networkTimeoutSeconds: 5,
            // Not a redirect to the sign-in or an error page.
            cacheableResponse: { statuses: [200] },
            expiration: { maxEntries: 20 },
          },
        },
      ],
      cleanupOutdatedCaches: true,
      clientsClaim: true,
      skipWaiting: false,
      inlineWorkboxRuntime: true,
      sourcemap: false,
    },
  };
}

/** The manifest, the icon for Apple's home screen and the frame's color in light and dark, in the app's page. */
export function pageTags(uiJson: string): Plugin {
  return {
    name: "aquarium-installable-app",
    transformIndexHtml() {
      const tokens = readTokens(uiJson);
      const color = (scheme: "light" | "dark") => ({
        tag: "meta",
        attrs: {
          name: "theme-color",
          content: tokens[scheme]["color-background"] ?? tokens.light["color-background"],
          media: `(prefers-color-scheme: ${scheme})`,
        },
        injectTo: "head" as const,
      });
      return [
        { tag: "link", attrs: { rel: "manifest", href: MANIFEST }, injectTo: "head" },
        { tag: "link", attrs: { rel: "apple-touch-icon", href: TOUCH_ICON }, injectTo: "head" },
        color("light"),
        color("dark"),
      ];
    },
  };
}
