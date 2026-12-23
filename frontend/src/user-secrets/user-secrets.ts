// What the signed-in user stores to sign in at other services (SEC-05, block `user-secrets`): the entries as the server
// lists them, never a secret, and the tone of their state. The names and purposes are texts of the program,
// `user_secrets.name.<name>` and `user_secrets.purpose.<name>`; an entry the program no longer asks for has none.
import { dirUserSecret, keys, type UserSecretList } from "../api/generated";
import type { Tone } from "../components/tone";

export type UserSecret = UserSecretList["secrets"][number];

/** What an entry is called and what it is for, as the user reads it. */
export interface Label {
  name: string;
  purpose: string;
}

export const TONES: Readonly<Record<UserSecret["state"], Tone>> = {
  missing: "secondary",
  stored: "success",
  unreadable: "warning",
  unused: "warning",
};

/** The signed-in user's entries: all of them, for the program asks for a handful at most. */
export const userSecretsQuery = {
  key: () => keys.dirUserSecret({}),
  query: ({ signal }: { signal: AbortSignal }) => dirUserSecret({}, { signal }),
};

/** Whether the user can store something for the entry, new or in place of the one before. */
export function storable(secret: UserSecret): boolean {
  return secret.state !== "unused";
}
