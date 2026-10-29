// The script of the Django pages (UI-03): the little htmx cannot do. It copies an error ID and counts down the wait of
// the sign-in throttle. htmx swaps new parts into a page, so it looks at every part htmx loads, each element once.

const COUNTDOWN = "[data-countdown]";
const started = new WeakSet<Element>();

/**
 * Counts the wait of a `[data-countdown]` element down and locks its form's button meanwhile. Its
 * `[data-countdown-text]` shows the seconds (`data-text` with `{seconds}`); at zero the element says `data-done`.
 */
export function countDown(element: HTMLElement, tick = 1000): void {
  const shown = element.querySelector<HTMLElement>("[data-countdown-text]");
  const button = element.closest("form")?.querySelector<HTMLButtonElement>("button[type=submit]");
  let left = Number(element.dataset.countdown);
  if (shown === null || !Number.isInteger(left) || left <= 0) {
    return;
  }
  if (button) {
    button.disabled = true;
  }
  const timer = setInterval(() => {
    left -= 1;
    if (!element.isConnected) {
      clearInterval(timer);
    } else if (left > 0) {
      shown.textContent = (shown.dataset.text ?? "").replace("{seconds}", String(left));
    } else {
      clearInterval(timer);
      element.textContent = element.dataset.done ?? "";
      if (button) {
        button.disabled = false;
      }
    }
  }, tick);
}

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

/** Starts the countdowns in a part of the page, each once. */
export function start(root: ParentNode): void {
  const found = [...root.querySelectorAll<HTMLElement>(COUNTDOWN)];
  if (root instanceof HTMLElement && root.matches(COUNTDOWN)) {
    found.push(root);
  }
  for (const element of found) {
    if (!started.has(element)) {
      started.add(element);
      countDown(element);
    }
  }
}

document.addEventListener("click", (event) => {
  const button =
    event.target instanceof Element ? event.target.closest<HTMLElement>("[data-copy]") : null;
  if (button) {
    void copy(button);
  }
});
document.addEventListener("htmx:load", (event) => {
  if (event.target instanceof HTMLElement) {
    start(event.target);
  }
});
start(document);
