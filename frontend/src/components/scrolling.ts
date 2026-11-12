// A region that scrolls (UI-14, WCAG 2.2 2.1.1), such as a wide table on a phone: while its content is larger than
// the region, the keyboard reaches it and the arrow keys scroll it, and a screen reader hears a group with a name (a
// group, not a landmark: its name is often its section's, which is a region already); while everything fits it is no
// stop of the keyboard. The name is the one given, else the table's caption, else the heading of the card or section
// around it, else the page's.
import type { Directive } from "vue";

const observers = new WeakMap<HTMLElement, ResizeObserver>();

function nameOf(element: HTMLElement, given: string | undefined): string {
  const found =
    given ??
    element.querySelector("caption")?.textContent ??
    element.closest(".card, section")?.querySelector("h1, h2, h3, .card-title")?.textContent ??
    document.querySelector("h1")?.textContent ??
    "";
  return found.trim();
}

/** Makes the region a stop of the keyboard with a name while it scrolls, and nothing while it does not. */
export function markScrolling(element: HTMLElement, given?: string): void {
  const scrolls =
    element.scrollWidth > element.clientWidth || element.scrollHeight > element.clientHeight;
  if (!scrolls) {
    element.removeAttribute("tabindex");
    element.removeAttribute("role");
    element.removeAttribute("aria-label");
    return;
  }
  element.tabIndex = 0;
  element.setAttribute("role", "group");
  element.setAttribute("aria-label", nameOf(element, given));
}

/** `v-scrollable` or `v-scrollable="name"` on the element that scrolls, such as `.table-responsive`. */
export const vScrollable: Directive<HTMLElement, string | undefined> = {
  mounted(element, binding) {
    markScrolling(element, binding.value);
    if (typeof ResizeObserver === "undefined") {
      return;
    }
    // The region's own size and its content's: a phone turned, rows that came.
    const observer = new ResizeObserver(() => markScrolling(element, binding.value));
    observer.observe(element);
    for (const child of element.children) {
      observer.observe(child);
    }
    observers.set(element, observer);
  },
  updated(element, binding) {
    markScrolling(element, binding.value);
  },
  unmounted(element) {
    observers.get(element)?.disconnect();
    observers.delete(element);
  },
};
