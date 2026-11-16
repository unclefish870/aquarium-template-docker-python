// The program's base path below a reverse proxy (SEC-07): Django names it in every page in
// <meta name="aquarium-base">, `/aquarium/` through a proxy that serves the program below that path, `/` directly at
// the container. Every address the frontend opens, of the API, the pages, the app and the service worker, goes through
// `address()`, so that one build serves every path; ESLint refuses a fixed address elsewhere (eslint.config.js). The
// addresses below are the program's own, as Django's urls.py has them, without the base path. Without the <meta>
// (Vitest, the dev server) the base path is `/`.
import { withBase, withoutBase } from "ufo";

/** The program's own addresses outside the API, without the base path. */
export const PAGES = {
  app: "/app/",
  login: "/login",
  logout: "/logout",
  loggedOut: "/logged-out",
  health: "/health",
  icon: "/icon.svg",
  alertIcon: "/icon-alert.svg",
  token: "/o/token/",
} as const;

const META = 'meta[name="aquarium-base"]';
let known: string | undefined;

/** The base path, `/aquarium/` or `/`. */
export function basePath(): string {
  known ??= document.querySelector<HTMLMetaElement>(META)?.content || "/";
  return known;
}

/** An address of the program, `/api/v1/session`, as the browser reaches it: below the base path. */
export function address(path: string): string {
  return withBase(path, basePath());
}

/** An address the browser shows, without the base path: one of the program's, as `next` carries it. */
export function inProgram(path: string): string {
  return withoutBase(path, basePath());
}

/** Forgets the base path read from the page, for example at the end of a test. */
export function forgetBasePath(): void {
  known = undefined;
}
