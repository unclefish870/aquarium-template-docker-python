// The program's base path below a reverse proxy (SEC-07): every address the frontend opens goes below it.
import { afterEach, describe, expect, it, vi } from "vitest";
import { address, basePath, forgetBasePath, inProgram, PAGES } from "../../src/api/base";
import { client, forgetAnswers, healthy } from "../../src/api/http";
import { signedOutAddress } from "../../src/app/session";
import { downloadAddress } from "../../src/transfer/upload";

function below(base: string): void {
  document.head.insertAdjacentHTML("beforeend", `<meta name="aquarium-base" content="${base}">`);
}

function fetched(): string[] {
  const addresses: string[] = [];
  vi.stubGlobal("fetch", async (target: string) => {
    addresses.push(target);
    return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
  });
  return addresses;
}

afterEach(() => {
  document.head.innerHTML = "";
  forgetBasePath();
  forgetAnswers();
  vi.unstubAllGlobals();
});

describe("the base path", () => {
  it("is / without the page's <meta>: directly at the container, on the dev server, in Vitest", () => {
    expect(basePath()).toBe("/");
    expect(address("/api/v1/session")).toBe("/api/v1/session");
    expect(inProgram("/app/jobs")).toBe("/app/jobs");
  });

  it("puts every address below the path the page names, by whole segments", () => {
    below("/aquarium/");
    expect(address("/api/v1/session")).toBe("/aquarium/api/v1/session");
    expect(address(PAGES.app)).toBe("/aquarium/app/");
    expect(address("/aquarium-old")).toBe("/aquarium/aquarium-old");
    expect(inProgram("/aquarium/app/jobs")).toBe("/app/jobs");
    expect(inProgram("/aquariumx/app/")).toBe("/aquariumx/app/");
  });

  it("is read once per page", () => {
    below("/aquarium/");
    expect(basePath()).toBe("/aquarium/");
    document.head.innerHTML = "";
    expect(basePath()).toBe("/aquarium/");
  });
});

describe("the addresses that use it", () => {
  it("are those of the API, the health check and the downloads", async () => {
    below("/aquarium/");
    const addresses = fetched();
    await client("csrf").call("GET", "/api/v1/session");
    await healthy();
    expect(addresses).toEqual(["/aquarium/api/v1/session", "/aquarium/health"]);
    expect(downloadAddress("backup", "a/b.tar")).toBe("/aquarium/api/v1/downloads/backup/a/b.tar");
  });

  it("include the page signed out, while `next` stays an address in the program", () => {
    below("/aquarium/");
    const at = { pathname: "/aquarium/app/events", search: "?a=1", hash: "" };
    const query = new URLSearchParams({ reason: "expired", next: "/app/events?a=1" });
    expect(signedOutAddress(at, "expired")).toBe(`/aquarium/logged-out?${query}`);
  });
});
