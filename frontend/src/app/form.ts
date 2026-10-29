// Forms (UI-08): values, the check with the Zod schema the generator writes from the catalog, an error per field
// and the server's answer. The browser checks what the server checks, so most mistakes show before a call; the
// server stays authoritative, and its `ErrorReport` goes to the field it names. On `412` the record changed since
// it was read: the input stays, and the form offers to reload.
import { computed, reactive, ref } from "vue";
import type { z } from "zod";
import { ApiError } from "../api/http";
import { problem } from "./feedback";
import { useTexts } from "./session";

type Fields<S extends z.ZodObject> = z.input<S>;
type Name<S extends z.ZodObject> = Extract<keyof Fields<S>, string>;

/** What useForm gives a component; reactive, so the template reads it without `.value`. */
export interface Form<S extends z.ZodObject> {
  values: Fields<S>;
  /** The message of each field that is wrong, in the interface's language. */
  errors: Partial<Record<Name<S>, string>>;
  /** For BootstrapVueNext's `state`: `false` for a wrong field, else `null` (no green "valid"). */
  state: (name: Name<S>) => false | null;
  /** What went wrong that belongs to no field; `null` while nothing did. */
  failure: string | null;
  /** The record changed since the form read it (412). */
  changed: boolean;
  busy: boolean;
  /** Whether a field is wrong. */
  invalid: boolean;
  /** Checks the values and sends them; `true` once the server took them. */
  send: () => Promise<boolean>;
  /** Clears the messages, for example when the form opens again. */
  reset: (values?: Fields<S>) => void;
}

export function useForm<S extends z.ZodObject>(
  schema: S,
  initial: Fields<S>,
  submit: (values: z.output<S>) => Promise<unknown>,
): Form<S> {
  const { t } = useTexts();
  const values = reactive({ ...initial }) as Fields<S>;
  const errors = ref<Partial<Record<Name<S>, string>>>({});
  const failure = ref<string | null>(null);
  const changed = ref(false);
  const busy = ref(false);
  const fields = new Set(Object.keys(schema.shape));

  function clear(): void {
    errors.value = {};
    failure.value = null;
    changed.value = false;
  }

  function field(name: string, message: string): void {
    if (fields.has(name)) {
      errors.value = { ...errors.value, [name]: message };
    } else {
      failure.value = message;
    }
  }

  async function send(): Promise<boolean> {
    clear();
    const checked = schema.safeParse(values);
    if (!checked.success) {
      for (const issue of checked.error.issues) {
        field(String(issue.path[0] ?? ""), issueText(issue, t));
      }
      return false;
    }
    busy.value = true;
    try {
      await submit(checked.data);
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.status === 412) {
        changed.value = true;
      } else if (error instanceof ApiError && error.report?.argument) {
        field(error.report.argument, error.report.message);
      } else {
        failure.value = problem(error, t);
      }
      return false;
    } finally {
      busy.value = false;
    }
  }

  function reset(again: Fields<S> = initial): void {
    clear();
    Object.assign(values, again);
  }

  return reactive({
    values,
    errors,
    state: (name: Name<S>) => (errors.value[name] === undefined ? null : false),
    failure,
    changed,
    busy,
    invalid: computed(() => Object.keys(errors.value).length > 0),
    send,
    reset,
  }) as Form<S>;
}

/** A Zod issue in the interface's language; Zod's own messages are English only (UI-15). */
export function issueText(
  issue: z.core.$ZodIssue,
  t: (key: string, params?: Record<string, number>) => string,
): string {
  if (issue.code === "too_small") {
    const minimum = Number(issue.minimum);
    if (issue.origin === "string") {
      return minimum <= 1 ? t("vue.form.required") : t("vue.form.too_short", { minimum });
    }
    return t("vue.form.too_small", { minimum });
  }
  if (issue.code === "too_big") {
    const maximum = Number(issue.maximum);
    return t(issue.origin === "string" ? "vue.form.too_long" : "vue.form.too_big", { maximum });
  }
  if (issue.code === "invalid_type" && issue.input === undefined) {
    return t("vue.form.required");
  }
  return t("vue.form.invalid");
}
