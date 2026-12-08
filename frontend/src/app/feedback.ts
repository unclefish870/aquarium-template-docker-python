// Feedback and confirmation (UI-07): `notify()` shows a toast, `confirm()` a dialog that first shows what a dry
// run found and, for a command marked `reauthenticate`, asks for the signed-in user's password (SEC-09). A toast of a
// change that can be taken back carries its undo: AppFeedback.vue shows the button and runs it. Both are interface
// state, so they live in a Pinia store (UI-08); AppFeedback.vue shows them. A command is run through them by
// `runConfirmed()`.
import { defineStore } from "pinia";
import { ref, shallowRef } from "vue";
import type { CommandInfo } from "../api/generated";
import { ApiError } from "../api/http";

export type NoteKind = "success" | "info" | "warning" | "danger";

/** Takes a change back; resolves to the message that says so. */
export type Undo = () => Promise<string>;

export interface Note {
  id: number;
  text: string;
  kind: NoteKind;
  undo?: Undo;
}

/** What `confirm()` asks; every text already in the interface's language. */
/** A line of a dry run: a sentence, or a value that changes, which the dialog shows word by word. */
export type PreviewLine = string | { label: string; before: string; after: string };

/** A narrower way of the same command, which the dialog offers as a checkbox beside the question. */
interface ConfirmOption {
  label: string;
  /** Whether the dialog offers it; asked once the dry run is there, which may tell. */
  offered: () => boolean;
}

export interface ConfirmRequest {
  title: string;
  question: string;
  /** The label of the button that does it, for example "Delete". */
  action: string;
  /** Deleting or otherwise hard to undo: the button shows it. */
  danger?: boolean;
  /** Runs the dry run and says in lines what the command would do; the dialog shows them before it asks. */
  preview?: () => Promise<readonly PreviewLine[]>;
  /** The command needs a fresh confirmation of the signed-in user's password, which the dialog asks for. */
  password?: boolean;
  option?: ConfirmOption;
}

/** The answer to a dialog: yes or no, and whether the option was chosen. */
export interface Answer {
  yes: boolean;
  chosen: boolean;
}

export interface Asking extends ConfirmRequest {
  answer: (yes: boolean, chosen?: boolean) => void;
}

export const useFeedback = defineStore("feedback", () => {
  const notes = ref<Note[]>([]);
  const asking = shallowRef<Asking | null>(null);
  let next = 1;

  /** Shows a short message that goes by itself; errors stay until closed. With `undo`, it offers to take it back. */
  function notify(text: string, kind: NoteKind = "success", undo?: Undo): void {
    notes.value = [
      ...notes.value,
      { id: next++, text, kind, ...(undo === undefined ? {} : { undo }) },
    ];
  }

  function dismiss(id: number): void {
    notes.value = notes.value.filter((note) => note.id !== id);
  }

  /** Asks; `yes` once the user confirmed (and the password was right), with the option they chose. */
  function ask(request: ConfirmRequest): Promise<Answer> {
    asking.value?.answer(false);
    return new Promise((resolve) => {
      asking.value = {
        ...request,
        answer: (yes, chosen = false) => {
          asking.value = null;
          resolve({ yes, chosen: yes && chosen });
        },
      };
    });
  }

  /** Asks; `true` once the user confirmed (and the password was right), `false` when they canceled. */
  async function confirm(request: ConfirmRequest): Promise<boolean> {
    return (await ask(request)).yes;
  }

  return { notes, asking, notify, dismiss, ask, confirm };
});

/** The flags a confirmed command is called with (UI-18); `chosen` is the dialog's option, for the caller. */
export interface Confirmation {
  dry_run?: boolean;
  confirm?: boolean;
  chosen?: boolean;
}

/**
 * Runs a command as the catalog asks (UI-07): a command with `confirm` first as a dry run, whose result
 * `describe` turns into the dialog's lines, then, once confirmed, with `confirm`; a command marked
 * `reauthenticate` after the signed-in user's password. An option of the request comes back as `chosen` in the flags of
 * the confirmed call. Returns the result, or `null` when the user canceled.
 */
export async function runConfirmed<T>(
  info: CommandInfo,
  request: Omit<ConfirmRequest, "preview" | "password">,
  call: (flags: Confirmation) => Promise<T>,
  describe: (dryRun: T) => readonly PreviewLine[] = () => [],
): Promise<T | null> {
  if (!info.confirm && !info.reauthenticate) {
    return call({});
  }
  const preview = info.confirm ? async () => describe(await call({ dry_run: true })) : undefined;
  const answer = await useFeedback().ask({ ...request, preview, password: info.reauthenticate });
  if (!answer.yes) {
    return null;
  }
  return call({
    ...(info.confirm ? { confirm: true } : {}),
    ...(answer.chosen ? { chosen: true } : {}),
  });
}

/** The text to show for a failed call: the server's message, or what went wrong on the way. */
export function problem(
  error: unknown,
  t: (key: string, params?: Record<string, number>) => string,
): string {
  if (error instanceof ApiError) {
    return error.report?.message ?? t("vue.error.unexpected", { status: error.status });
  }
  return t("vue.error.network");
}
