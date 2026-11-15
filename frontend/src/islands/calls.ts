// The islands' calls of the API (UI-03, UI-18): the sign-in and the setup without a session, the confirmation of the
// password on the consent page (block `external-access`), with the CSRF token of
// the cookie Django names. Through api/http.ts like every call of the app, but without the generated client, whose
// schemas the islands do not need; its types still describe every answer.
import type {
  ConfirmationInput, // aquarium:block external-access
  JobQueued,
  PasswordCheck,
  RestoreState,
  SetupCheckInput,
  SetupCodeInput,
  SetupInput,
  SetupPreview,
  SetupPreviewInput,
  SetupRestoreInput,
  SignInCodeInput, // aquarium:block two-factor
  SignInInput,
  SignInStep,
} from "../api/generated";
import { ApiError, client } from "../api/http";

export function islandCalls(csrfCookie: string) {
  const api = client(csrfCookie);
  return {
    signIn: (input: SignInInput) => api.call<SignInStep>("POST", "/api/v1/sign-in", input),
    // aquarium:begin block two-factor
    signInCode: (input: SignInCodeInput) =>
      api.call<SignInStep>("POST", "/api/v1/sign-in/code", input),
    signInEnroll: (input: SignInCodeInput) =>
      api.call<SignInStep>("POST", "/api/v1/sign-in/enroll", input),
    // aquarium:end block two-factor
    setupCode: (input: SetupCodeInput) => api.call<undefined>("POST", "/api/v1/setup/code", input),
    setup: (input: SetupInput) => api.call<SignInStep>("POST", "/api/v1/setup", input),
    setupCheck: (input: SetupCheckInput) =>
      api.call<PasswordCheck>("POST", "/api/v1/setup/check", input),
    setupPreview: (input: SetupPreviewInput) =>
      api.call<SetupPreview>("POST", "/api/v1/setup/preview", input),
    setupRestore: (input: SetupRestoreInput) =>
      api.call<JobQueued>("POST", "/api/v1/setup/restore", input),
    setupRestored: (job: number) => api.call<RestoreState>("GET", `/api/v1/setup/restore/${job}`),
    // aquarium:begin block external-access
    confirm: (input: ConfirmationInput) =>
      api.call<undefined>("POST", "/api/v1/confirmation", input),
    // aquarium:end block external-access
  };
}

/** How a failed call ended, for the form: the throttle's wait, a refusal at a field, or a message. */
export type Failure =
  | { kind: "wait"; seconds: number }
  | { kind: "refused"; status: number; message: string; argument: string | null };

/** What a failed call means; a call that never reached the program says so in the island's words. */
export function failure(error: unknown, t: (key: string) => string): Failure {
  if (error instanceof ApiError) {
    if (error.status === 429 && error.retryAfter !== null) {
      return { kind: "wait", seconds: error.retryAfter };
    }
    const message = error.report?.message ?? t("web.error.other");
    return {
      kind: "refused",
      status: error.status,
      message,
      argument: error.report?.argument ?? null,
    };
  }
  return { kind: "refused", status: 0, message: t("web.island.unreached"), argument: null };
}
