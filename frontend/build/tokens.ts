// The design tokens of config/frontend/ui.json as a Sass module (UI-11). The build checks the file as the program's
// start check does (src/app/entrypoints/web/theme.py), so that no value can end a Sass declaration, and writes every
// token as a variable: `$color-text`, `$space`, …, and `$dark-color-text` for each colour in the dark scheme (the
// light value where ui.json has no dark one). The maps `$light` and `$dark` hold the same values for loops.
// `$sidebar-scheme` and `$dark-sidebar-scheme` say whether the sidebar is light or dark in each scheme, from its
// background, for its scroll bar and whatever else the browser draws in it.
import { readFileSync } from "node:fs";

const SCHEMA_VERSION = 1;
const NAME = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;
// A value cannot end its declaration or the rule (Sass and CSS injection).
const UNSAFE = /[;{}<>\\\n\r]/;
const COLOR = /^#[0-9a-f]{6}$/i;

// The tokens the stylesheet reads with the look of the template's sample design as fallback, so that ui.json may
// leave them out: the sidebar, the bar, the headings and the icons (UI-11). `color-icon` is not shipped; without it
// icons keep the colour of their text.
export const OPTIONAL: readonly string[] = [
  "color-sidebar-background",
  "color-sidebar-text",
  "color-sidebar-muted",
  "color-sidebar-active",
  "color-sidebar-active-background",
  "color-sidebar-border",
  "color-sidebar-focus",
  "color-header-background",
  "color-heading",
  "font-heading",
  "color-icon",
];

const SIDEBAR_COLORS = OPTIONAL.filter((name) => name.startsWith("color-sidebar-"));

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
  // The sidebar's colors come all or none: the fallbacks draw a dark sidebar, which one light background of its own
  // would turn into light text on light, a pair no check would see (UI-14); theme.py checks the same.
  const missing = SIDEBAR_COLORS.filter((name) => !(name in light));
  if (missing.length > 0 && missing.length < SIDEBAR_COLORS.length) {
    throw invalid(`the sidebar's colors come all or none; missing: ${missing.join(", ")}`);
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
  // Without its own colour the sidebar is the sample design's: the dark scheme's surface in both.
  const sidebar = (values: Record<string, string | undefined>) =>
    scheme(values["color-sidebar-background"] ?? darkValues["color-surface"]);
  return [
    "// Generated from config/frontend/ui.json by frontend/build/tokens.ts (UI-11).",
    ...Object.entries(light).map(([name, value]) => `$${name}: (${value});`),
    ...Object.entries(darkValues).map(([name, value]) => `$dark-${name}: (${value});`),
    `$light: ${map(light)};`,
    `$dark: ${map(darkValues)};`,
    `$sidebar-scheme: ${sidebar(light)};`,
    `$dark-sidebar-scheme: ${sidebar(darkValues)};`,
    "",
  ].join("\n");
}

/**
 * Whether a background is light or dark: dark when white on it has more contrast than black (WCAG 2.2's relative
 * luminance, as theme.py works it out). Without a colour the sample design's dark sidebar.
 */
export function scheme(background: string | undefined): "light" | "dark" {
  if (background === undefined || !COLOR.test(background)) {
    return "dark";
  }
  const luminance = relativeLuminance(background);
  return (1 + 0.05) / (luminance + 0.05) >= (luminance + 0.05) / 0.05 ? "dark" : "light";
}

// Below this a channel of sRGB is linear (WCAG 2.2, relative luminance).
const LINEAR_UP_TO = 0.04045;

function relativeLuminance(color: string): number {
  const [red, green, blue] = [1, 3, 5].map((start) => {
    const channel = Number.parseInt(color.slice(start, start + 2), 16) / 255;
    return channel <= LINEAR_UP_TO ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}
