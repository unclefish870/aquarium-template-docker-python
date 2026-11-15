// The warning for access from outside without HTTPS (SEC-07, UI-18, block `external-access`): tokens and client
// secrets travel in every call. The browser knows how it reached the program, also behind a reverse proxy that
// answers with HTTPS, so the page asks it rather than the server.

/** The host names that never leave the machine. */
const LOOPBACK = /^(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])$/;

/** Whether the page was reached without HTTPS from another machine than the program's. */
export function withoutHttps(where: Pick<Location, "protocol" | "hostname">): boolean {
  return where.protocol !== "https:" && !LOOPBACK.test(where.hostname);
}
