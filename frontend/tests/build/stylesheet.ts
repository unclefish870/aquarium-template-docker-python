// The stylesheet as the build writes it (UI-06): site.scss through Sass with the template's importers, then the step
// on the CSS. For the tests of the stylesheet and of the classes the interface uses.
import { resolve } from "node:path";
import postcss from "postcss";
import { compile } from "sass";
import { cssProperties, sassOptions } from "../../build/styles.ts";

export const FRONTEND = resolve(import.meta.dirname, "../..");
export const UI_JSON = resolve(FRONTEND, "../config/frontend/ui.json");

export function build(
  entry = "src/styles/site.scss",
  uiJson = UI_JSON,
): { css: string; warnings: string[] } {
  const warnings: string[] = [];
  const result = compile(resolve(FRONTEND, entry), {
    ...sassOptions(uiJson, FRONTEND),
    logger: { warn: (message) => warnings.push(message) },
  });
  return { css: step(result.css, uiJson), warnings };
}

export function step(css: string, uiJson = UI_JSON): string {
  return postcss([cssProperties(uiJson)]).process(css, { from: undefined }).css;
}
