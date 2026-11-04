import { afterEach, describe, expect, it, vi } from "vitest";
import { copy } from "../../src/pages/main.ts";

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
