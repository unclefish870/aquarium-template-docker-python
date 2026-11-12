// The keyboard shortcuts (STK-02): which keys each one takes, that a single character never fires while typing, and
// that a pressed shortcut runs its action once and keeps the browser from doing its own.

import { afterEach, describe, expect, it, vi } from "vitest";
import { effectScope } from "vue";
import { SHORTCUTS, useShortcuts } from "../../src/app/shortcuts";

/** A key pressed on the given target, or on the document. */
function key(init: KeyboardEventInit, target: EventTarget = document): KeyboardEvent {
  const event = new KeyboardEvent("keydown", { bubbles: true, cancelable: true, ...init });
  target.dispatchEvent(event);
  return event;
}

function field(tag: string, editable = false): HTMLElement {
  const element = document.createElement(tag);
  if (editable) {
    element.contentEditable = "true";
    // jsdom does not work out isContentEditable from the attribute.
    Object.defineProperty(element, "isContentEditable", { value: true });
  }
  document.body.append(element);
  return element;
}

afterEach(() => {
  document.body.replaceChildren();
});

describe("the palette", () => {
  const { matches } = SHORTCUTS.palette;
  const pressed = (init: KeyboardEventInit) => matches(new KeyboardEvent("keydown", init));

  it("opens with Ctrl+K or ⌘K, in either case", () => {
    expect(pressed({ key: "k", ctrlKey: true })).toBe(true);
    expect(pressed({ key: "K", ctrlKey: true })).toBe(true);
    expect(pressed({ key: "k", metaKey: true })).toBe(true);
  });

  it("not with Alt, without Ctrl or ⌘, or with another key", () => {
    expect(pressed({ key: "k", ctrlKey: true, altKey: true })).toBe(false);
    expect(pressed({ key: "k" })).toBe(false);
    expect(pressed({ key: "j", ctrlKey: true })).toBe(false);
  });
});

describe("the help", () => {
  const { matches } = SHORTCUTS.help;
  const on = (target: EventTarget, init: KeyboardEventInit) => {
    const event = new KeyboardEvent("keydown", init);
    Object.defineProperty(event, "target", { value: target });
    return matches(event);
  };

  it("opens with ? outside a field, also when the target is no element", () => {
    expect(on(document.body, { key: "?" })).toBe(true);
    expect(on(document, { key: "?" })).toBe(true);
    expect(on(field("button"), { key: "?" })).toBe(true);
  });

  it("not with Ctrl or ⌘, not with another key", () => {
    expect(on(document.body, { key: "?", ctrlKey: true })).toBe(false);
    expect(on(document.body, { key: "?", metaKey: true })).toBe(false);
    expect(on(document.body, { key: "/" })).toBe(false);
  });

  it("never while typing into a field, a text area, a select or anything editable", () => {
    for (const target of [field("input"), field("textarea"), field("select"), field("div", true)]) {
      expect(on(target, { key: "?" }), target.tagName).toBe(false);
    }
  });
});

describe("useShortcuts", () => {
  function listening() {
    const actions = { palette: vi.fn(), help: vi.fn() };
    const scope = effectScope();
    scope.run(() => useShortcuts(actions));
    return { actions, stop: () => scope.stop() };
  }

  it("runs the action of the shortcut once and keeps the browser from its own", () => {
    const { actions, stop } = listening();
    const event = key({ key: "k", ctrlKey: true });
    expect(actions.palette).toHaveBeenCalledOnce();
    expect(actions.help).not.toHaveBeenCalled();
    expect(event.defaultPrevented).toBe(true);
    key({ key: "?" }, field("button"));
    expect(actions.help).toHaveBeenCalledOnce();
    stop();
    key({ key: "?" });
    expect(actions.help).toHaveBeenCalledOnce();
  });

  it("leaves every other key alone", () => {
    const { actions, stop } = listening();
    const event = key({ key: "a" });
    expect(event.defaultPrevented).toBe(false);
    expect(actions.palette).not.toHaveBeenCalled();
    expect(actions.help).not.toHaveBeenCalled();
    stop();
  });

  it("ignores a key another handler took, or one that composes a character", () => {
    const { actions, stop } = listening();
    const taken = new KeyboardEvent("keydown", { key: "?", bubbles: true, cancelable: true });
    taken.preventDefault();
    document.dispatchEvent(taken);
    key({ key: "?", isComposing: true });
    expect(actions.help).not.toHaveBeenCalled();
    stop();
  });
});
