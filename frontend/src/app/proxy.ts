// Whether a reverse proxy with HTTPS stands in front of the program without being trusted (SEC-07): the browser came
// over HTTPS, the program saw plain HTTP. Then its cookies are not marked secure and the throttles count the proxy's
// address; an administrator adds the proxy to web.trusted_proxies.

/** Whether the browser's HTTPS did not reach the program; `https` is the session's, unknown while it loads. */
export function proxyNotTrusted(
  where: Pick<Location, "protocol">,
  https: boolean | undefined,
): boolean {
  return where.protocol === "https:" && https === false;
}
