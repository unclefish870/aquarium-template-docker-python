// Two-factor sign-in on the account page (block two-factor, SEC-09): set up after the password, the QR code drawn
// from the server's numbers, the first code, the recovery codes once; switched off after the confirmation.
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TwoFactorSetup } from "../../src/api/generated";
import { enabled, mountApp as mounted, shown, typeInto, unmountAll } from "../app/mount";
import { answers, SESSION, server } from "../server";

async function mountApp(path: string) {
  const app = await mounted(path);
  await flushPromises();
  await flushPromises();
  return app;
}

afterEach(unmountAll);

const SETUP: TwoFactorSetup = {
  schema_version: 1,
  name: "ada",
  secret: "JBSWY3DPEHPK3PXP",
  uri: "otpauth://totp/aquarium:ada?secret=JBSWY3DPEHPK3PXP",
  qr_side: 29,
  qr_path: "M4 4h1v1h-1z",
};

const dialogButton = (label: string) => enabled(".modal button", label);

describe("two-factor sign-in", () => {
  it("is set up with the password, the QR code and the first code, then shows the recovery codes", async () => {
    const calls: string[] = [];
    server.use(
      http.post("/api/v1/confirmation", () => {
        calls.push("confirmation");
        return new HttpResponse(null, { status: 204 });
      }),
      http.post("/api/v1/new/two-factor", () => {
        calls.push("new");
        return HttpResponse.json(SETUP);
      }),
      http.post("/api/v1/edit/two-factor", async ({ request }) => {
        calls.push(`edit ${JSON.stringify(await request.json())}`);
        return HttpResponse.json({
          schema_version: 1,
          name: "ada",
          enabled: true,
          recovery_codes: ["AAAA-BBBB", "CCCC-DDDD"],
        });
      }),
    );
    const { wrapper } = await mountApp("/account");
    expect(wrapper.text()).toContain("Two-factor sign-in");
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Set up …")
      ?.trigger("click");
    typeInto(await shown<HTMLInputElement>(".modal input[type=password]"), "my phrase");
    (await dialogButton("Continue")).click();
    await vi.waitFor(() => expect(calls).toEqual(["confirmation", "new"]));
    await flushPromises();
    const qr = wrapper.find("svg[role=img]");
    expect(qr.attributes("viewBox")).toBe("0 0 29 29");
    expect(qr.find("path").attributes("d")).toBe("M4 4h1v1h-1z");
    expect(wrapper.text()).toContain("JBSWY3DPEHPK3PXP");
    await wrapper.find("input[autocomplete=one-time-code]").setValue("123456");
    await wrapper
      .find("input[autocomplete=one-time-code]")
      .element.closest("form")
      ?.dispatchEvent(new Event("submit"));
    await vi.waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2]).toBe('edit {"code":"123456"}');
    await flushPromises();
    expect(wrapper.findAll("li code").map((code) => code.text())).toEqual([
      "AAAA-BBBB",
      "CCCC-DDDD",
    ]);
  });

  it("is switched off after the dry run and the password", async () => {
    server.use(answers.session({ ...SESSION, account: { ...SESSION.account, two_factor: true } }));
    const sent: string[] = [];
    server.use(
      http.post("/api/v1/confirmation", () => new HttpResponse(null, { status: 204 })),
      http.delete("/api/v1/del/two-factor", ({ request }) => {
        sent.push(new URL(request.url).search);
        return HttpResponse.json({
          schema_version: 1,
          name: "ada",
          enabled: false,
          recovery_codes: [],
        });
      }),
    );
    const { wrapper } = await mountApp("/account");
    expect(wrapper.find(".card-actions").text()).toBe("On");
    await wrapper
      .findAll("button")
      .find((button) => button.text() === "Switch off …")
      ?.trigger("click");
    typeInto(await shown<HTMLInputElement>(".modal input[type=password]"), "my phrase");
    (await dialogButton("Switch off")).click();
    await vi.waitFor(() => expect(sent).toEqual(["?dry_run=true", "?confirm=true"]));
  });

  it("is not offered without the block", async () => {
    server.use(answers.session({ ...SESSION, account: { ...SESSION.account, two_factor: null } }));
    const { wrapper } = await mountApp("/account");
    expect(wrapper.text()).not.toContain("Two-factor sign-in");
  });
});
