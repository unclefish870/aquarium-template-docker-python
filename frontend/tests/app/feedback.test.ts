// notify() and confirm() (UI-07): a command with confirmation shows its dry run first; one marked `reauthenticate`
// asks for the signed-in user's password, which goes to POST /api/v1/confirmation (SEC-09).
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { type CommandInfo, commands } from "../../src/api/generated";
import AppFeedback from "../../src/app/AppFeedback.vue";
import { type Confirmation, runConfirmed, useFeedback } from "../../src/app/feedback";
import { server } from "../server";
import { enabled, fill, mountPart, shown, unmountAll } from "./mount";

afterEach(() => {
  unmountAll();
});

const REQUEST = {
  title: "Delete schedule",
  question: "Delete the schedule nightly?",
  action: "Delete",
  danger: true,
};

/** The dialog's button `label`, once the dialog is open. */
const button = (label: string) => shown<HTMLButtonElement>(".modal button", label);

/** The same, once it can be pressed. */
const pressable = (label: string) => enabled(".modal button", label);

async function dialog() {
  await mountPart(AppFeedback);
}

describe("runConfirmed", () => {
  it("calls a command without confirmation at once", async () => {
    const calls: Confirmation[] = [];
    const info: CommandInfo = { ...commands.dirJob };
    await dialog();
    expect(await runConfirmed(info, REQUEST, async (flags) => calls.push(flags))).toBe(1);
    expect(calls).toEqual([{}]);
  });

  it("shows the dry run, then calls with confirm once confirmed", async () => {
    const calls: Confirmation[] = [];
    await dialog();
    const done = runConfirmed(
      commands.delSchedule,
      REQUEST,
      async (flags) => {
        calls.push(flags);
        return flags.dry_run ? "would delete" : "deleted";
      },
      (preview) => [`It ${preview} nightly.`],
    );
    expect((await shown(".modal-title")).textContent).toBe("Delete schedule");
    await shown(".modal li", "It would delete nightly.");
    expect((await button("Delete")).className).toContain("btn-danger");
    (await pressable("Delete")).click();
    expect(await done).toBe("deleted");
    expect(calls).toEqual([{ dry_run: true }, { confirm: true }]);
  });

  it("does nothing when the user cancels", async () => {
    const calls: Confirmation[] = [];
    await dialog();
    const done = runConfirmed(commands.delSchedule, REQUEST, async (flags) => calls.push(flags));
    (await pressable("Cancel")).click();
    expect(await done).toBeNull();
    expect(calls).toEqual([{ dry_run: true }]);
  });

  it("cannot run when the dry run failed, and says why", async () => {
    await dialog();
    void runConfirmed(commands.delSchedule, REQUEST, async () => {
      throw new TypeError("Failed to fetch");
    });
    await vi.waitFor(() =>
      expect(document.querySelector(".modal .alert")?.textContent).toContain(
        "The server cannot be reached.",
      ),
    );
    expect((await button("Delete")).disabled).toBe(true);
  });

  it("asks for the signed-in user's password first, and runs only when it is right", async () => {
    const sent: unknown[] = [];
    server.use(
      http.post("/api/v1/confirmation", async ({ request }) => {
        const body = (await request.json()) as { password: string };
        sent.push(body);
        if (body.password !== "right") {
          const error = {
            message: "The password is wrong.",
            exit_code: 2,
            error_id: null,
            argument: "password",
          };
          return HttpResponse.json({ schema_version: 1, error }, { status: 403 });
        }
        return new HttpResponse(null, { status: 204 });
      }),
    );
    await dialog();
    const done = runConfirmed(
      commands.delUser,
      REQUEST,
      async (flags) => flags,
      () => ["ben goes."],
    );
    const field = await shown<HTMLInputElement>(".modal input[type=password]");
    expect(field.autocomplete).toBe("current-password");
    (await pressable("Delete")).click();
    await flushPromises();
    expect(document.querySelector(".modal .invalid-feedback")?.textContent).toBe(
      "Please fill this in.",
    );
    for (const [index, password] of ["wrong", "right"].entries()) {
      await fill(".modal input[type=password]", password);
      (await pressable("Delete")).click();
      await vi.waitFor(() => expect(sent).toHaveLength(index + 1));
    }
    expect(sent).toEqual([{ password: "wrong" }, { password: "right" }]);
    expect(await done).toEqual({ confirm: true });
  });
});

describe("notify", () => {
  it("shows a message as a status, an error as an alert", async () => {
    await dialog();
    const feedback = useFeedback();
    feedback.notify("Saved.");
    feedback.notify("Failed.", "danger");
    await shown(".toast", "Failed.");
    const toasts = [...document.querySelectorAll(".toast")];
    expect(toasts.map((toast) => toast.textContent?.trim())).toEqual(["Saved.", "Failed."]);
    expect(toasts.map((toast) => toast.getAttribute("role"))).toEqual(["status", "alert"]);
  });
});
