// Demo data for the workbench's examples (UI-12): names, places, dates and numbers from Faker, in the language of the
// interface. A fixed seed and a fixed reference date give the same data at every visit, so that the screenshots of
// the interface tests compare. Only the workbench uses Faker; it never reaches a shipped program (vite.config.ts).
import type { Faker } from "@faker-js/faker";
import { faker as german } from "@faker-js/faker/locale/de";
import { faker as english } from "@faker-js/faker/locale/en";

/** The day the demo data's dates are counted from. */
export const REFERENCE = new Date("2026-01-15T09:30:00Z");

/**
 * Faker in the language, started at `seed`: the same seed gives the same data. Each example asks with a seed of its
 * own, so that adding one does not change the others.
 */
export function demo(language: string, seed: number): Faker {
  const faker = language === "de" ? german : english;
  faker.seed(seed);
  faker.setDefaultRefDate(REFERENCE);
  return faker;
}
