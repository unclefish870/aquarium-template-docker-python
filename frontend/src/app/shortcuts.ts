// The keyboard shortcuts of the app (STK-02), registered in this one place: what the help with `?` lists is what
// the app reacts to. A shortcut of a single character never fires while the user types into a field.
import { useEventListener } from "@vueuse/core";

export interface Shortcut {
  /** The keys as the help shows them. */
  keys: readonly string[];
  /** The key of the text that says what it does. */
  text: string;
  matches: (event: KeyboardEvent) => boolean;
}

export const SHORTCUTS = {
  palette: {
    keys: ["Ctrl", "K"],
    text: "vue.keys.palette",
    // ⌘ on a Mac, Ctrl everywhere else; both work everywhere.
    matches: (event) =>
      (event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k",
  },
  help: {
    keys: ["?"],
    text: "vue.keys.help",
    matches: (event) => event.key === "?" && !event.ctrlKey && !event.metaKey && !typing(event),
  },
} as const satisfies Record<string, Shortcut>;

export type ShortcutName = keyof typeof SHORTCUTS;

/** Whether the key goes into a field: an input, a text area, a select or anything editable. */
export function typing(event: KeyboardEvent): boolean {
  const target = event.target;
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/** Calls the action of every shortcut pressed while the calling component lives. */
export function useShortcuts(actions: Record<ShortcutName, () => void>): void {
  useEventListener(document, "keydown", (event: KeyboardEvent) => {
    if (event.defaultPrevented || event.isComposing) {
      return;
    }
    for (const [name, shortcut] of Object.entries(SHORTCUTS) as [ShortcutName, Shortcut][]) {
      if (shortcut.matches(event)) {
        event.preventDefault();
        actions[name]();
        return;
      }
    }
  });
}
