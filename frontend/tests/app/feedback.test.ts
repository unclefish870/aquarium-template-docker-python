// notify() and confirm() (UI-07): a command with confirmation shows its dry run first; one marked `reauthenticate`
// asks for the own password, which goes to POST /api/v1/confirmation (SEC-09).
import { flushPromises } from "@vue/test-utils";
import { HttpResponse, http } from "msw";
import { afterEach, describe, expect, it } from "vitest";
import { type CommandInfo, commands } from "../../src/api/generated";
import AppFeedback from "../../src/app/AppFeedback.vue";
import { type Confirmation, runConfirmed, useFeedback } from "../../src/app/feedback";
import { server } from "../server";
import { mountPart, unmountAll } from "./mount";

afterEach(() => {
  unmountAll();
});

const REQUEST = {
  title: "Delete schedule",
  question: "Delete the schedule nightly?",
  action: "Delete",
  danger: true,
};

function button(label: string): HTMLButtonElement {
  const found = [...document.querySelectorAll<HTMLButtonElement>(".modal button")].find(
    (element) => element.textContent?.trim() === label,
  );
  if (found === undefined) {
    throw new Error(`no button ${label}`);
  }
  return found;
}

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
    await flushPromises();
    expect(document.querySelector(".modal-title")?.textContent).toBe("Delete schedule");
    expect(document.querySelector(".modal li")?.textContent?.trim()).toBe(
      "It would delete nightly.",
    );
    expect(button("Delete").className).toContain("btn-danger");
    button("Delete").click();
    expect(await done).toBe("deleted");
    expect(calls).toEqual([{ dry_run: true }, { confirm: true }]);
  });

  it("does nothing when the user cancels", async () => {
    const calls: Confirmation[] = [];
    await dialog();
    const done = runConfirmed(commands.delSchedule, REQUEST, async (flags) => calls.push(flags));
    await flushPromises();
    button("Cancel").click();
    expect(await done).toBeNull();
    expect(calls).toEqual([{ dry_run: true }]);
  });

  it("cannot run when the dry run failed, and says why", async () => {
    await dialog();
    void runConfirmed(commands.delSchedule, REQUEST, async () => {
      throw new TypeError("Failed to fetch");
    });
    await flushPromises();
    expect(document.querySelector(".modal .alert")?.textContent).toContain(
      "The server cannot be reached.",
    );
    expect(button("Delete").disabled).toBe(true);
  });

  it("asks for the own password first, and runs only when it is right", async () => {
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
    await flushPromises();
    const field = document.querySelector<HTMLInputElement>(".modal input[type=password]");
    expect(field?.autocomplete).toBe("current-password");
    button("Delete").click();
    await flushPromises();
    expect(document.querySelector(".modal .invalid-feedback")?.textContent).toBe(
      "Please fill this in.",
    );
    for (const password of ["wrong", "right"]) {
      if (field !== null) {
        field.value = password;
        field.dispatchEvent(new Event("input"));
      }
      button("Delete").click();
      await flushPromises();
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
    await flushPromises();
    const toasts = [...document.querySelectorAll(".toast")];
    expect(toasts.map((toast) => toast.textContent?.trim())).toEqual(["Saved.", "Failed."]);
    expect(toasts.map((toast) => toast.getAttribute("role"))).toEqual(["status", "alert"]);
  });
});
