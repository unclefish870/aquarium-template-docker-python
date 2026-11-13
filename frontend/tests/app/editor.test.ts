// The code editor, the diff view and the word diff: CodeMirror in the program's wrapper, with its texts and no
// styles of its own in the page but CodeMirror's base theme.
import { language as languageFacet } from "@codemirror/language";
import { openSearchPanel } from "@codemirror/search";
import { EditorState } from "@codemirror/state";
import { EditorView, runScopeHandlers } from "@codemirror/view";
import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import CodeEditor from "../../src/components/CodeEditor.vue";
import DiffView from "../../src/components/DiffView.vue";
import { basics, editing, LANGUAGES, loadLanguage, oneLine } from "../../src/components/editor";
import WordDiff from "../../src/components/WordDiff.vue";
import { TEXTS } from "../server";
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
      modelValue: "backup",
      singleLine: true,
      onEnter: () => entered++,
      "onUpdate:modelValue": (value: unknown) => changed.push(value),
    });
    await settle();
    const view = EditorView.findFromDOM(document.querySelector(".cm-editor") as HTMLElement);
    view?.dispatch({ changes: { from: 6, insert: "\n--dry-run\n" } });
    expect(changed.at(-1)).toBe("backup --dry-run ");
    view?.contentDOM.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(entered).toBe(1);
    expect(content()?.textContent).toBe("backup --dry-run ");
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

  it("loads each language it names, and plain text as none", async () => {
    for (const language of LANGUAGES) {
      const state = EditorState.create({ extensions: await loadLanguage(language) });
      expect(state.facet(languageFacet)?.name ?? "text").toBe(
        language === "shell" ? "shell" : language,
      );
    }
  });
});

// CodeMirror's own words and the program's text for each (UI-15).
const PHRASES: Record<string, string> = {
  Find: "vue.editor.find",
  Replace: "vue.editor.replace",
  next: "vue.editor.next",
  previous: "vue.editor.previous",
  all: "vue.editor.all",
  "match case": "vue.editor.match_case",
  regexp: "vue.editor.regexp",
  "by word": "vue.editor.by_word",
  replace: "vue.editor.replace_one",
  "replace all": "vue.editor.replace_all",
  close: "vue.editor.close",
  "current match": "vue.editor.current_match",
  "on line": "vue.editor.on_line",
  "replaced $ matches": "vue.editor.replaced",
  "replaced match on line $": "vue.editor.replaced_on_line",
  "Go to line": "vue.editor.go_to_line",
  go: "vue.editor.go",
  "Folded lines": "vue.editor.folded",
  "Unfolded lines": "vue.editor.unfolded",
  "folded code": "vue.editor.folded_code",
  unfold: "vue.editor.unfold",
  "Fold line": "vue.editor.fold_line",
  "Unfold line": "vue.editor.unfold_line",
  "Selection deleted": "vue.editor.deleted",
  "Control character": "vue.editor.control_character",
  Diagnostics: "vue.editor.diagnostics",
  "No diagnostics": "vue.editor.no_diagnostics",
  Completions: "vue.editor.completions",
};

const t = (key: string) => TEXTS.texts[key] ?? `no text ${key}`;

/** A plain view with the shared parts, outside any component. */
function plainView(doc: string, ...more: ReturnType<typeof editing>[]): EditorView {
  const parent = document.body.appendChild(document.createElement("div"));
  return new EditorView({
    parent,
    state: EditorState.create({ doc, extensions: [basics(t), ...more] }),
  });
}

function press(view: EditorView, key: string, modifiers: KeyboardEventInit = {}): boolean {
  return runScopeHandlers(view, new KeyboardEvent("keydown", { key, ...modifiers }), "editor");
}

describe("the parts every view of code has", () => {
  it("say CodeMirror's words in the program's language", () => {
    const state = EditorState.create({ extensions: basics(t) });
    for (const [phrase, key] of Object.entries(PHRASES)) {
      expect(TEXTS.texts[key], key).toBeDefined();
      expect(state.phrase(phrase), phrase).toBe(TEXTS.texts[key]);
    }
  });

  it("number and fold the lines, wrap long ones and search from the top", () => {
    const view = plainView("def a():\n    return 1\n");
    expect(view.dom.querySelector(".cm-lineNumbers")).not.toBeNull();
    expect(view.dom.querySelector(".cm-foldGutter")).not.toBeNull();
    expect(view.contentDOM.classList.contains("cm-lineWrapping")).toBe(true);
    openSearchPanel(view);
    expect(view.dom.querySelector(".cm-panels-top .cm-search")).not.toBeNull();
    expect(
      view.dom.querySelector<HTMLInputElement>(".cm-search input[name=search]")?.placeholder,
    ).toBe(t("vue.editor.find"));
    view.destroy();
  });

  it("answer the keys for search and indent", async () => {
    const view = plainView("def a():\n    return 1\n", await loadLanguage("python"));
    expect(press(view, "f", { ctrlKey: true })).toBe(true);
    expect(view.dom.querySelector(".cm-search")).not.toBeNull();
    view.focus();
    view.dispatch({ selection: { anchor: 0 } });
    expect(press(view, "]", { ctrlKey: true })).toBe(true);
    expect(view.state.doc.line(1).text).toBe("  def a():");
    expect(press(view, "[", { ctrlKey: true })).toBe(true);
    expect(view.state.doc.line(1).text).toBe("def a():");
    view.destroy();
  });

  it("give the page's nonce to CodeMirror's styles, when the page has one", () => {
    const meta = document.head.appendChild(document.createElement("meta"));
    meta.name = "csp-nonce";
    meta.content = "abc123";
    try {
      expect(EditorState.create({ extensions: basics(t) }).facet(EditorView.cspNonce)).toBe(
        "abc123",
      );
    } finally {
      meta.remove();
    }
    expect(EditorState.create({ extensions: basics(t) }).facet(EditorView.cspNonce)).toBe("");
  });

  it("as one line, leave the cursor where one types and a mere move of it alone", () => {
    const view = plainView(
      "backup now",
      oneLine(() => {}),
    );
    view.dispatch({ selection: { anchor: 3 } });
    expect(view.state.selection.main.head).toBe(3);
    view.dispatch({ changes: { from: 6, insert: "x" }, selection: { anchor: 7 } });
    expect(view.state.doc.toString()).toBe("backupx now");
    expect(view.state.selection.main.head).toBe(7);
    view.destroy();
  });

  it("in a changeable editor, mark the active line and undo a change", () => {
    const view = plainView("one", editing());
    expect(view.dom.querySelector(".cm-activeLine")).not.toBeNull();
    expect(view.dom.querySelector(".cm-activeLineGutter")).not.toBeNull();
    view.dispatch({ changes: { from: 3, insert: " two" }, userEvent: "input" });
    expect(press(view, "z", { ctrlKey: true })).toBe(true);
    expect(view.state.doc.toString()).toBe("one");
    view.destroy();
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
