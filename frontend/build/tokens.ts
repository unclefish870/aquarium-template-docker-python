// The design tokens of config/frontend/ui.json as a Sass module (UI-11). The build checks the file as the program's
// start check does (src/app/entrypoints/web/theme.py), so that no value can end a Sass declaration, and writes every
// token as a variable: `$color-text`, `$space`, …, and `$dark-color-text` for each colour in the dark scheme (the
// light value where ui.json has no dark one). The maps `$light` and `$dark` hold the same values for loops.
import { readFileSync } from "node:fs";

export const SCHEMA_VERSION = 1;
const NAME = /^[a-z][a-z0-9]*(-[a-z0-9]+)*$/;
// A value cannot end its declaration or the rule (Sass and CSS injection).
const UNSAFE = /[;{}<>\\\n\r]/;
const COLOR = /^#[0-9a-f]{6}$/i;

export interface Tokens {
  light: Record<string, string>;
  dark: Record<string, string>;
}

export class TokenError extends Error {}

export function readTokens(path: string): Tokens {
  let content: unknown;
  try {
    content = JSON.parse(readFileSync(path, "utf-8"));
  } catch (error) {
    throw new TokenError(`${path}: ${String(error)}`);
  }
  return checkTokens(path, content);
}

export function checkTokens(path: string, content: unknown): Tokens {
  const invalid = (detail: string) => new TokenError(`${path}: ${detail}`);
  if (!isObject(content) || content.schema_version !== SCHEMA_VERSION) {
    throw invalid(`schema_version must be ${SCHEMA_VERSION}`);
  }
  const light = section(invalid, content.tokens, "tokens");
  const dark = section(invalid, content.dark ?? {}, "dark");
  for (const name of Object.keys(dark)) {
    if (!name.startsWith("color-") || !(name in light)) {
      throw invalid(`dark.${name} names no color token`);
    }
  }
  return { light, dark };
}

function section(
  invalid: (detail: string) => Error,
  value: unknown,
  name: string,
): Record<string, string> {
  if (!isObject(value)) {
    throw invalid(`${name} must be an object`);
  }
  const tokens: Record<string, string> = {};
  for (const [key, token] of Object.entries(value)) {
    if (!NAME.test(key)) {
      throw invalid(`${name}.${key} is no valid name`);
    }
    if (typeof token !== "string" || token.trim() === "" || UNSAFE.test(token)) {
      throw invalid(`${name}.${key} is no valid CSS value`);
    }
    if (key.startsWith("color-") && !COLOR.test(token)) {
      throw invalid(`${name}.${key} must be a color as #rrggbb`);
    }
    tokens[key] = token.trim();
  }
  return tokens;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

// Every value in parentheses, so that a list such as a font stack stays one value.
export function tokensModule({ light, dark }: Tokens): string {
  const colors = Object.keys(light).filter((name) => name.startsWith("color-"));
  const darkValues = Object.fromEntries(colors.map((name) => [name, dark[name] ?? light[name]]));
  const map = (values: Record<string, string | undefined>) =>
    `(\n${Object.entries(values)
      .map(([name, value]) => `  "${name}": (${value}),`)
      .join("\n")}\n)`;
  return [
    "// Generated from config/frontend/ui.json by frontend/build/tokens.ts (UI-11).",
    ...Object.entries(light).map(([name, value]) => `$${name}: (${value});`),
    ...Object.entries(darkValues).map(([name, value]) => `$dark-${name}: (${value});`),
    `$light: ${map(light)};`,
    `$dark: ${map(darkValues)};`,
    "",
  ].join("\n");
}
