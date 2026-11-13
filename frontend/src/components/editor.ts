// What the code editor and the diff view share (STK-02): CodeMirror 6 with the languages the template knows, loaded
// only when a view needs one, the program's texts for CodeMirror's own words (UI-15), and highlighting through
// classes, so that the colours come from the tokens in the editor's partial and no styles are written into the page.
import { closeBrackets, closeBracketsKeymap, completionKeymap } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import {
  bracketMatching,
  foldGutter,
  foldKeymap,
  indentOnInput,
  StreamLanguage,
  syntaxHighlighting,
} from "@codemirror/language";
import { lintKeymap } from "@codemirror/lint";
import { highlightSelectionMatches, search, searchKeymap } from "@codemirror/search";
import { EditorState, type Extension, Prec } from "@codemirror/state";
import {
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
} from "@codemirror/view";
import { classHighlighter } from "@lezer/highlight";
import type { UseTexts } from "../texts";

/** The languages of the editor; `text` is plain text. */
export const LANGUAGES = [
  "text",
  "json",
  "yaml",
  "markdown",
  "python",
  "sql",
  "toml",
  "shell",
] as const;

export type EditorLanguage = (typeof LANGUAGES)[number];

/** Loads a language's support on first use, so that the app's bundle carries none of them. */
export async function loadLanguage(language: EditorLanguage): Promise<Extension> {
  switch (language) {
    case "json":
      return (await import("@codemirror/lang-json")).json();
    case "yaml":
      return (await import("@codemirror/lang-yaml")).yaml();
    case "markdown":
      return (await import("@codemirror/lang-markdown")).markdown();
    case "python":
      return (await import("@codemirror/lang-python")).python();
    case "sql":
      return (await import("@codemirror/lang-sql")).sql();
    case "toml":
      return StreamLanguage.define((await import("@codemirror/legacy-modes/mode/toml")).toml);
    case "shell":
      return StreamLanguage.define((await import("@codemirror/legacy-modes/mode/shell")).shell);
    case "text":
      return [];
  }
}

/** CodeMirror's own words, as its phrases name them, and the program's text for each. */
const phraseKeys = (): Readonly<Record<string, string>> => ({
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
});

/** CodeMirror's words in the program's language; `$` stays, CodeMirror puts the number there. */
function phrases(t: UseTexts["t"]): Extension {
  return EditorState.phrases.of(
    Object.fromEntries(Object.entries(phraseKeys()).map(([phrase, key]) => [phrase, t(key)])),
  );
}

/**
 * The nonce the page's content security policy names for style elements (SEC-08): CodeMirror writes its base theme
 * into one. Django puts it into the app's page; the dev server's policy allows inline styles without it.
 */
function cspNonce(): Extension {
  const nonce = document.querySelector<HTMLMetaElement>('meta[name="csp-nonce"]')?.content;
  return nonce ? EditorView.cspNonce.of(nonce) : [];
}

/**
 * The parts every view of code has: line numbers, folding, search, matching brackets and highlighting by class.
 * Tab moves the focus as everywhere else on the page (WCAG 2.1.2); Ctrl+] and Ctrl+[ indent.
 */
export function basics(t: UseTexts["t"]): Extension {
  return [
    cspNonce(),
    phrases(t),
    lineNumbers(),
    foldGutter(),
    drawSelection(),
    bracketMatching(),
    highlightSelectionMatches(),
    search({ top: true }),
    syntaxHighlighting(classHighlighter),
    EditorView.lineWrapping,
    keymap.of([...defaultKeymap, ...searchKeymap, ...foldKeymap, ...lintKeymap]),
  ];
}

/** What only a changeable editor has: history, the active line, closing brackets and completion's keys. */
export function editing(): Extension {
  return [
    history(),
    highlightActiveLine(),
    highlightActiveLineGutter(),
    indentOnInput(),
    closeBrackets(),
    keymap.of([...closeBracketsKeymap, ...historyKeymap, ...completionKeymap]),
  ];
}

/**
 * One line, as a form field: line breaks, typed or pasted, become spaces, and Enter does what a form's field does,
 * `enter`; while a completion is open, Enter takes it (its keys come first).
 */
export function oneLine(enter: () => void): Extension {
  return [
    EditorState.transactionFilter.of((transaction) => {
      if (!transaction.docChanged || transaction.newDoc.lines === 1) {
        return transaction;
      }
      const text = transaction.newDoc.toString().replace(/\r?\n/g, " ");
      return [
        transaction,
        { changes: { from: 0, to: transaction.newDoc.length, insert: text }, sequential: true },
      ];
    }),
    Prec.high(
      keymap.of([
        {
          key: "Enter",
          run: () => {
            enter();
            return true;
          },
        },
      ]),
    ),
  ];
}
