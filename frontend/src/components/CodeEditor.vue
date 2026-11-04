<script setup lang="ts">
// The code editor of the template (STK-02): CodeMirror 6 in a wrapper of the program's own, for values that are code
// or longer text, such as a setting, a schedule's command line or a document. Changeable or only for reading, with
// the language's highlighting, search (Ctrl+F), completion from a source the view gives, and the server's problems
// marked where they are (UI-15). Tab leaves the editor like any other field. As one line (`singleLine`) it is a form's
// field: no line numbers, line breaks become spaces, and Enter sends `enter`.
import { autocompletion, type CompletionSource } from "@codemirror/autocomplete";
import { type Diagnostic, setDiagnostics } from "@codemirror/lint";
import { Compartment, EditorState } from "@codemirror/state";
import { EditorView, placeholder as placeholderText } from "@codemirror/view";
import { onBeforeUnmount, onMounted, useTemplateRef, watch } from "vue";
import { useTexts } from "../texts";
import { basics, type EditorLanguage, editing, loadLanguage, oneLine } from "./editor";

/** A problem in the text, as characters from the start; the server's check names them. */
export interface EditorProblem {
  from: number;
  to: number;
  message: string;
  severity?: Diagnostic["severity"];
}

const model = defineModel<string>({ default: "" });

const props = withDefaults(
  defineProps<{
    language?: EditorLanguage;
    readonly?: boolean;
    /** The id of the element that names the editor, such as its <label>. */
    labelledby?: string;
    placeholder?: string;
    /** Completion while one types. */
    complete?: CompletionSource;
    problems?: readonly EditorProblem[];
    /** The result of the form's check: `false` marks the editor invalid, `null` leaves it unchecked. */
    state?: boolean | null;
    /** One line, as a form's field. */
    singleLine?: boolean;
  }>(),
  {
    language: "text",
    labelledby: undefined,
    placeholder: undefined,
    complete: undefined,
    problems: () => [],
    state: null,
    singleLine: false,
  },
);
const emit = defineEmits<{ enter: [] }>();

const { t } = useTexts();
const host = useTemplateRef<HTMLDivElement>("host");
const languageSlot = new Compartment();
const accessSlot = new Compartment();
const completionSlot = new Compartment();
const attributesSlot = new Compartment();
let view: EditorView | undefined;

// Only for reading, the text still takes the focus, so that one can search, select and copy it.
function accessFor(readonly: boolean) {
  return [
    EditorState.readOnly.of(readonly),
    readonly ? EditorView.contentAttributes.of({ "aria-readonly": "true" }) : [],
  ];
}

function completionFor(source: CompletionSource | undefined) {
  return source === undefined ? [] : autocompletion({ override: [source] });
}

function contentAttributes() {
  return EditorView.contentAttributes.of({
    ...(props.labelledby === undefined ? {} : { "aria-labelledby": props.labelledby }),
    ...(props.state === false ? { "aria-invalid": "true" } : {}),
  });
}

function showProblems(problems: readonly EditorProblem[]): void {
  if (view === undefined) {
    return;
  }
  const length = view.state.doc.length;
  view.dispatch(
    setDiagnostics(
      view.state,
      problems.map((problem) => ({
        from: Math.min(problem.from, length),
        to: Math.min(Math.max(problem.to, problem.from), length),
        message: problem.message,
        severity: problem.severity ?? "error",
      })),
    ),
  );
}

async function useLanguage(name: EditorLanguage): Promise<void> {
  const support = await loadLanguage(name);
  if (view !== undefined && name === props.language) {
    view.dispatch({ effects: languageSlot.reconfigure(support) });
  }
}

onMounted(() => {
  view = new EditorView({
    parent: host.value as HTMLDivElement,
    state: EditorState.create({
      doc: model.value,
      extensions: [
        basics(t),
        props.readonly ? [] : editing(),
        props.singleLine ? oneLine(() => emit("enter")) : [],
        languageSlot.of([]),
        accessSlot.of(accessFor(props.readonly)),
        completionSlot.of(completionFor(props.complete)),
        attributesSlot.of(contentAttributes()),
        props.placeholder === undefined ? [] : placeholderText(props.placeholder),
        EditorView.updateListener.of((update) => {
          // A text the model set is not given back to it.
          const text = update.state.doc.toString();
          if (update.docChanged && text !== model.value) {
            model.value = text;
          }
        }),
      ],
    }),
  });
  showProblems(props.problems);
  void useLanguage(props.language);
});

onBeforeUnmount(() => {
  view?.destroy();
  view = undefined;
});

watch(model, (text) => {
  if (view !== undefined && text !== view.state.doc.toString()) {
    view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text } });
  }
});
watch(
  () => props.language,
  (name) => void useLanguage(name),
);
watch(
  () => props.readonly,
  (readonly) => view?.dispatch({ effects: accessSlot.reconfigure(accessFor(readonly)) }),
);
watch(
  () => props.complete,
  (source) => view?.dispatch({ effects: completionSlot.reconfigure(completionFor(source)) }),
);
watch(
  () => [props.labelledby, props.state],
  () => view?.dispatch({ effects: attributesSlot.reconfigure(contentAttributes()) }),
);
watch(
  () => props.problems,
  (problems) => showProblems(problems),
);

defineExpose({
  /** Puts the focus into the editor, as a form does with its first invalid field. */
  focus: () => view?.focus(),
});
</script>

<template>
  <div
    ref="host"
    class="code-editor"
    :class="{ 'is-invalid': state === false, 'is-readonly': readonly, 'is-line': singleLine }"
  />
</template>
