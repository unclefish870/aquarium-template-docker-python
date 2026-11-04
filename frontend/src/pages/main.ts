// The script of the Django pages, the error and maintenance pages (UI-03): the little htmx cannot do. It shows the theme
// the app showed last and copies an error ID; one listener on the document serves every part htmx swaps in.
import { showLastTheme } from "../last-theme";

showLastTheme();

/**
 * Copies the text of the element a `[data-copy]` button names. Browsers allow the clipboard only on HTTPS and
 * localhost; elsewhere it selects the text for the keyboard. Its `[data-copy-status]` neighbour says which.
 */
export async function copy(button: HTMLElement): Promise<void> {
  const source = document.querySelector(button.dataset.copy ?? "");
  const status = button.parentElement?.querySelector<HTMLElement>("[data-copy-status]");
  if (source === null || !status) {
    return;
  }
  try {
    await navigator.clipboard.writeText(source.textContent ?? "");
    status.textContent = button.dataset.copied ?? "";
  } catch {
    getSelection()?.selectAllChildren(source);
    status.textContent = button.dataset.selected ?? "";
  }
}

document.addEventListener("click", (event) => {
  const button =
    event.target instanceof Element ? event.target.closest<HTMLElement>("[data-copy]") : null;
  if (button) {
    void copy(button);
  }
});
