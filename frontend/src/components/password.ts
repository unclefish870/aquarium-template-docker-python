// How hard a new password is to guess (SEC-09, UI-08): zxcvbn-ts with the common and the German dictionaries, loaded
// only when a password field asks, so that the app's bundle carries none of them. The score is a hint while one
// types; the server's password rules decide.
import type { ZxcvbnFactory } from "@zxcvbn-ts/core";

/** zxcvbn's score: 0 too guessable … 4 very unguessable. */
export type Strength = 0 | 1 | 2 | 3 | 4;

let checker: Promise<ZxcvbnFactory> | undefined;

async function load(): Promise<ZxcvbnFactory> {
  const [
    { ZxcvbnFactory },
    common,
    // aquarium:begin language de
    german,
    // aquarium:end language de
  ] = await Promise.all([
    import("@zxcvbn-ts/core"),
    import("@zxcvbn-ts/language-common"),
    // aquarium:begin language de
    import("@zxcvbn-ts/language-de"),
    // aquarium:end language de
  ]);
  return new ZxcvbnFactory({
    dictionary: {
      ...common.dictionary,
      // aquarium:begin language de
      ...german.dictionary,
      // aquarium:end language de
    },
    graphs: common.adjacencyGraphs,
  });
}

/** The score of a password; the account's name and the program's count as guessable words. */
export async function strength(password: string, words: readonly string[]): Promise<Strength> {
  checker ??= load();
  return (await checker).check(password, [...words]).score;
}
