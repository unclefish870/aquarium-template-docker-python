// Feedback and confirmation (UI-07): `notify()` shows a toast, `confirm()` a dialog that first shows what a dry
// run found and, for a command marked `reauthenticate`, asks for the own password (SEC-09). Both are interface
// state, so they live in a Pinia store (UI-08); AppFeedback.vue shows them. A command is run through them by
// `runConfirmed()`.
import { defineStore } from "pinia";
import { ref, shallowRef } from "vue";
import type { CommandInfo } from "../api/generated";
import { ApiError } from "../api/http";

export type NoteKind = "success" | "info" | "warning" | "danger";

export interface Note {
  id: number;
  text: string;
  kind: NoteKind;
}

/** What `confirm()` asks; every text already in the interface's language. */
export interface ConfirmRequest {
  title: string;
  question: string;
  /** The label of the button that does it, for example "Delete". */
  action: string;
  /** Deleting or otherwise hard to undo: the button shows it. */
  danger?: boolean;
  /** Runs the dry run and says in lines what the command would do; the dialog shows them before it asks. */
  preview?: () => Promise<readonly string[]>;
  /** The command needs a fresh confirmation of the own password, which the dialog asks for. */
  password?: boolean;
}

export interface Asking extends ConfirmRequest {
  answer: (yes: boolean) => void;
}

export const useFeedback = defineStore("feedback", () => {
  const notes = ref<Note[]>([]);
  const asking = shallowRef<Asking | null>(null);
  let next = 1;

  /** Shows a short message that goes by itself; errors stay until closed. */
  function notify(text: string, kind: NoteKind = "success"): void {
    notes.value = [...notes.value, { id: next++, text, kind }];
  }

  function dismiss(id: number): void {
    notes.value = notes.value.filter((note) => note.id !== id);
  }

  /** Asks; `true` once the user confirmed (and the password was right), `false` when they cancelled. */
  function confirm(request: ConfirmRequest): Promise<boolean> {
    asking.value?.answer(false);
    return new Promise((resolve) => {
      asking.value = {
        ...request,
        answer: (yes) => {
          asking.value = null;
          resolve(yes);
        },
      };
    });
  }

  return { notes, asking, notify, dismiss, confirm };
});

/** The flags a confirmed command is called with (UI-18). */
export interface Confirmation {
  dry_run?: boolean;
  confirm?: boolean;
}

/**
 * Runs a command as the catalog asks (UI-07): a command with `confirm` first as a dry run, whose result
 * `describe` turns into the dialog's lines, then, once confirmed, with `confirm`; a command marked
 * `reauthenticate` after the own password. Returns the result, or `null` when the user cancelled.
 */
export async function runConfirmed<T>(
  info: CommandInfo,
  request: Omit<ConfirmRequest, "preview" | "password">,
  call: (flags: Confirmation) => Promise<T>,
  describe: (dryRun: T) => readonly string[] = () => [],
): Promise<T | null> {
  if (!info.confirm && !info.reauthenticate) {
    return call({});
  }
  const preview = info.confirm ? async () => describe(await call({ dry_run: true })) : undefined;
  const yes = await useFeedback().confirm({ ...request, preview, password: info.reauthenticate });
  if (!yes) {
    return null;
  }
  return call(info.confirm ? { confirm: true } : {});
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
