// The code editor, the diff view and the word diff: CodeMirror in the program's wrapper, with its texts and no
// styles of its own in the page but CodeMirror's base theme.
import { EditorView } from "@codemirror/view";
import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import CodeEditor from "../../src/components/CodeEditor.vue";
import DiffView from "../../src/components/DiffView.vue";
import { LANGUAGES, loadLanguage } from "../../src/components/editor";
import WordDiff from "../../src/components/WordDiff.vue";
import { mountPart, unmountAll } from "./mount";

afterEach(unmountAll);

const content = () => document.querySelector<HTMLElement>(".cm-content");

async function settle() {
  await flushPromises();
  await vi.dynamicImportSettled();
  await flushPromises();
}

describe("the code editor", () => {
  it("shows the model's text and gives back what one types", async () => {
    const changed: unknown[] = [];
    const wrapper = await mountPart(CodeEditor, {
      modelValue: '{"a": 1}',
      language: "json",
      labelledby: "label",
      "onUpdate:modelValue": (value: unknown) => changed.push(value),
    });
    await settle();
    expect(content()?.textContent).toBe('{"a": 1}');
    expect(content()?.getAttribute("aria-labelledby")).toBe("label");
    expect(content()?.getAttribute("contenteditable")).toBe("true");
    // Typing goes through CodeMirror's view; the model follows its document, and the document the model.
    const view = EditorView.findFromDOM(document.querySelector(".cm-editor") as HTMLElement);
    view?.dispatch({ changes: { from: 6, to: 7, insert: "2" } });
    expect(changed).toEqual(['{"a": 2}']);
    await wrapper.setProps({ modelValue: '{"a": 3}' });
    expect(content()?.textContent).toBe('{"a": 3}');
    expect(changed).toEqual(['{"a": 2}']);
  });

  it("as one line, turns line breaks into spaces and sends Enter on, with no line numbers", async () => {
    const changed: unknown[] = [];
    let entered = 0;
    await mountPart(CodeEditor, {
      modelValue: "dump",
      singleLine: true,
      onEnter: () => entered++,
      "onUpdate:modelValue": (value: unknown) => changed.push(value),
    });
    await settle();
    const view = EditorView.findFromDOM(document.querySelector(".cm-editor") as HTMLElement);
    view?.dispatch({ changes: { from: 4, insert: "\n--reference\n" } });
    expect(changed.at(-1)).toBe("dump --reference ");
    view?.contentDOM.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(entered).toBe(1);
    expect(content()?.textContent).toBe("dump --reference ");
    expect(document.querySelector(".code-editor")?.classList.contains("is-line")).toBe(true);
  });

  it("highlights by class, in the language it loads on first use", async () => {
    await mountPart(CodeEditor, { modelValue: '{"key": true}', language: "json" });
    await settle();
    const classes = [...document.querySelectorAll(".cm-content span")].map(
      (span) => span.className,
    );
    expect(classes).toContain("tok-propertyName");
    expect(classes).toContain("tok-bool");
  });

  it("marks itself read only and invalid for screen readers too", async () => {
    const wrapper = await mountPart(CodeEditor, {
      modelValue: "x",
      readonly: true,
      state: false,
    });
    await settle();
    expect(wrapper.classes()).toEqual(expect.arrayContaining(["is-readonly", "is-invalid"]));
    expect(content()?.getAttribute("aria-readonly")).toBe("true");
    expect(content()?.getAttribute("aria-invalid")).toBe("true");
  });

  it("marks the server's problems where they are", async () => {
    await mountPart(CodeEditor, {
      modelValue: "level: louder",
      language: "yaml",
      problems: [{ from: 7, to: 13, message: "Not a level" }],
    });
    await settle();
    expect(document.querySelector(".cm-lintRange-error")?.textContent).toBe("louder");
  });

  it("knows every language it names", async () => {
    for (const language of LANGUAGES) {
      await expect(loadLanguage(language)).resolves.toBeDefined();
    }
  });
});

describe("the diff view", () => {
  it("shows the removed and the added lines in one column", async () => {
    await mountPart(DiffView, { before: "a\nb\nc", after: "a\nB\nc" });
    await settle();
    expect(document.querySelector(".cm-deletedChunk")?.textContent).toContain("b");
    expect(document.querySelector(".cm-changedLine")?.textContent).toBe("B");
    expect(content()?.getAttribute("aria-label")).toBe("Changes");
    expect(content()?.getAttribute("aria-readonly")).toBe("true");
  });

  it("says so when nothing changed", async () => {
    const wrapper = await mountPart(DiffView, { before: "same", after: "same" });
    await settle();
    expect(wrapper.text()).toBe("No changes.");
    expect(document.querySelector(".cm-editor")).toBeNull();
    await wrapper.setProps({ after: "other" });
    await settle();
    expect(document.querySelector(".cm-editor")).not.toBeNull();
  });
});

describe("the word diff", () => {
  it("strikes the removed words through and marks the added ones, with words for screen readers", async () => {
    const wrapper = await mountPart(WordDiff, {
      before: "log level info",
      after: "log level debug",
    });
    expect(wrapper.find("del").text()).toBe("removed: info");
    expect(wrapper.find("ins").text()).toBe("added: debug");
    expect(wrapper.text()).toBe("log level removed: infoadded: debug");
  });
});
