// The second factor at the sign-in (block two-factor, SEC-09): the code after the password, the setup an
// administrator must do first with its recovery codes, and the way back when the second step took too long.
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import type { SignInStep } from "../../src/api/generated";
import SignInIsland from "../../src/islands/SignInIsland.vue";
import { fill, mountIsland, refusal, send, unmountAll } from "../islands/mount";
import { server } from "../server";

afterEach(unmountAll);

function step(step: SignInStep["step"], more: Partial<SignInStep> = {}): SignInStep {
  return {
    schema_version: 1,
    step,
    next: "/app/",
    secret: null,
    qr: null,
    recovery_codes: [],
    ...more,
  };
}

describe("the second factor at the sign-in", () => {
  it("asks for the code after the password, with the focus on its field", async () => {
    const codes: unknown[] = [];
    server.use(
      http.post("/api/v1/sign-in", () => HttpResponse.json(step("code"))),
      http.post("/api/v1/sign-in/code", async ({ request }) => {
        codes.push(await request.json());
        return codes.length === 1
          ? HttpResponse.json(...Object.values(refusal(401, "This code is not right.", "code")))
          : HttpResponse.json(step("done", { next: "/app/jobs" }));
      }),
    );
    const { wrapper, opened } = await mountIsland(SignInIsland, { next: "/app/jobs" });
    await fill(wrapper, { username: "anna", password: "secret phrase" });
    await send(wrapper, "Sign in");
    expect(wrapper.find("h1").text()).toBe("Second factor");
    expect(document.activeElement?.id).toMatch(/-code$/);
    await fill(wrapper, { code: " 000000 " });
    await send(wrapper, "Confirm");
    expect(wrapper.find(".invalid-feedback").text()).toBe("This code is not right.");
    await fill(wrapper, { code: "123456" });
    await send(wrapper, "Confirm");
    expect(codes).toEqual([{ code: "000000" }, { code: "123456" }]);
    expect(opened).toEqual(["/app/jobs"]);
  });

  it("starts again with the password when the second step took too long", async () => {
    const late = refusal(401, "The sign-in took too long. Start again with your password.");
    server.use(
      http.post("/api/v1/sign-in", () => HttpResponse.json(step("code"))),
      http.post("/api/v1/sign-in/code", () => HttpResponse.json(late.body, late.init)),
    );
    const { wrapper } = await mountIsland(SignInIsland, { next: "/app/" });
    await fill(wrapper, { username: "anna", password: "secret phrase" });
    await send(wrapper, "Sign in");
    await fill(wrapper, { code: "123456" });
    await send(wrapper, "Confirm");
    expect(wrapper.find("h1").text()).toBe("Sign in");
    expect(wrapper.find('[role="alert"]').text()).toContain("took too long");
    expect((wrapper.find('input[id$="-password"]').element as HTMLInputElement).value).toBe("");
  });

  it("sets it up for an administrator with the QR code, then shows the recovery codes once", async () => {
    const enroll = step("enroll", { secret: "ABCDEF", qr: { side: 21, path: "M0 0h7v7h-7z" } });
    server.use(
      http.post("/api/v1/sign-in", () => HttpResponse.json(enroll)),
      http.post("/api/v1/sign-in/enroll", () =>
        HttpResponse.json(
          step("recovery", { recovery_codes: ["aaaa-bbbb", "cccc-dddd"], next: "/app/jobs" }),
        ),
      ),
    );
    const { wrapper, opened } = await mountIsland(SignInIsland, { next: "/app/jobs" });
    await fill(wrapper, { username: "anna", password: "secret phrase" });
    await send(wrapper, "Sign in");
    expect(wrapper.find("h1").text()).toBe("Set up two-factor sign-in");
    expect(wrapper.find("svg[role='img'] path").attributes("d")).toBe("M0 0h7v7h-7z");
    expect(wrapper.find("code").text()).toBe("ABCDEF");
    await fill(wrapper, { code: "123456" });
    await send(wrapper, "Switch on");
    expect(wrapper.findAll("li code").map((one) => one.text())).toEqual(["aaaa-bbbb", "cccc-dddd"]);
    expect(wrapper.find("a.btn-primary").attributes("href")).toBe("/app/jobs");
    expect(opened).toEqual([]);
  });
});
