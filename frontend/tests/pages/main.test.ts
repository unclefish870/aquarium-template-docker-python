import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { copy, countDown, start } from "../../src/pages/main.ts";

function waitPart(seconds: number): HTMLElement {
  document.body.innerHTML = `
    <form>
      <div id="wait" data-countdown="${seconds}" data-done="Try again now.">
        <span data-countdown-text data-text="Wait {seconds} s.">Wait ${seconds} s.</span>
      </div>
      <button type="submit">Sign in</button>
    </form>`;
  return document.getElementById("wait") as HTMLElement;
}

describe("the countdown of the sign-in throttle", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("counts down, locks the button and frees it at zero", () => {
    const wait = waitPart(3);
    const button = document.querySelector("button") as HTMLButtonElement;
    countDown(wait);
    expect(button.disabled).toBe(true);
    vi.advanceTimersByTime(1000);
    expect(wait.textContent).toContain("Wait 2 s.");
    vi.advanceTimersByTime(2000);
    expect(wait.textContent).toBe("Try again now.");
    expect(button.disabled).toBe(false);
  });

  it("stops once htmx removed the part", () => {
    const wait = waitPart(3);
    countDown(wait);
    wait.remove();
    vi.advanceTimersByTime(5000);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("starts each countdown once, also on the part htmx loaded itself", () => {
    const wait = waitPart(2);
    start(wait);
    start(document);
    expect(vi.getTimerCount()).toBe(1);
  });

  it("ignores a wait that is no positive number", () => {
    const wait = waitPart(0);
    countDown(wait);
    expect((document.querySelector("button") as HTMLButtonElement).disabled).toBe(false);
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("copying an error ID", () => {
  function errorPart(): HTMLButtonElement {
    document.body.innerHTML = `
      <p><code id="error-id">E-1234</code>
      <button type="button" data-copy="#error-id" data-copied="Copied." data-selected="Selected.">Copy</button>
      <span data-copy-status></span></p>`;
    return document.querySelector("button") as HTMLButtonElement;
  }

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("writes the ID into the clipboard", async () => {
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    await copy(errorPart());
    expect(writeText).toHaveBeenCalledWith("E-1234");
    expect(document.querySelector("[data-copy-status]")?.textContent).toBe("Copied.");
  });

  it("selects the ID where the browser has no clipboard (HTTP)", async () => {
    vi.stubGlobal("navigator", {});
    await copy(errorPart());
    expect(getSelection()?.toString()).toBe("E-1234");
    expect(document.querySelector("[data-copy-status]")?.textContent).toBe("Selected.");
  });

  it("copies on a click", async () => {
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    errorPart().click();
    await vi.waitFor(() => expect(writeText).toHaveBeenCalledWith("E-1234"));
  });
});
