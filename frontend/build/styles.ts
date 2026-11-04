// How the stylesheet is built (UI-06, UI-11): the Sass of src/styles on two kinds of modules that are not its files,
//
//   aquarium:tokens   the design tokens of ui.json (tokens.ts)
//   pkg:@tabler/core  Tabler's Sass, with its own Bootstrap 5.3, as Sass modules (src/styles/_tabler.scss)
//
// and one step on the CSS that Sass writes, for every stylesheet of the build (cssProperties). Dart Sass's
// deprecation warnings stay silent for Tabler's sources only (quietDeps: they are dependencies); the own Sass builds
// without any. The canonical URL of the tokens is ui.json itself, so that the dev server builds the stylesheet again
// when the file changes.
import { pathToFileURL } from "node:url";
import type { AtRule, Plugin, Rule } from "postcss";
import { type Importer, NodePackageImporter } from "sass";
import { readTokens, tokensModule } from "./tokens.ts";

export const TOKENS = "aquarium:tokens";

// The prefix of every custom property that is not a token (STK-06): Bootstrap's, which BootstrapVueNext reads too.
export const PREFIX = "--bs-";

// Selectors of Tabler's theme switches, which the template does not use (UI-06): its old class and attribute for the
// colour mode and its runtime settings of navbar, base colour, primary colour, radius and font. The account's theme
// is `data-bs-theme` on <html> alone.
export const THEME_SWITCHES =
  /\.theme-(dark|light)\b|\[data-theme[=\]]|\[data-bs-(navbar-theme|theme-[a-z]+)[=\]]/;

// The account's dark mode, and the selector that stands for a device set to dark without the account's choice.
const DARK = /^(:root)?\[data-bs-theme=(["']?)dark\2\]/;
const DEVICE_DARK = ":root:not([data-bs-theme=light])";
const ACCOUNT_DARK = ":root[data-bs-theme=dark]";
const DEVICE_DARK_MEDIA = /^\(\s*prefers-color-scheme\s*:\s*dark\s*\)$/;

// The options of the Sass compiler, for Vite and the tests. uiJson: config/frontend/ui.json; frontend: the folder
// whose node_modules holds Tabler.
export function sassOptions(
  uiJson: string,
  frontend: string,
): { importers: (Importer<"sync"> | NodePackageImporter)[]; quietDeps: boolean } {
  return {
    importers: [tokenImporter(uiJson), new NodePackageImporter(frontend)],
    quietDeps: true,
  };
}

export function tokenImporter(uiJson: string): Importer<"sync"> {
  const tokens = pathToFileURL(uiJson);
  return {
    canonicalize(url) {
      return url === TOKENS ? tokens : null;
    },
    load(url) {
      return url.href === tokens.href
        ? { contents: tokensModule(readTokens(uiJson)), syntax: "scss" }
        : null;
    },
  };
}

// The step on the CSS (STK-06, UI-11):
//
// - One prefix: Tabler's sources write their custom properties without one; every name that is neither a token of
//   ui.json nor prefixed gets `--bs-`, where it is set and where it is read.
// - The dark mode applies when the account chose it (`data-bs-theme="dark"` on <html>, set by the pages and the app)
//   and, without a choice, when the device is set to dark: every rule for the account's dark mode is repeated for
//   the device. Bootstrap and Tabler alone do one or the other; the account's "light" wins over a dark device. A rule
//   written only for a dark device (BootstrapVueNext's sort icons) applies to the account's dark mode as well, and on
//   a dark device only without the account's "light".
// - Tabler's theme switches leave the selectors; a rule with nothing else leaves the stylesheet.
export function cssProperties(uiJson: string): Plugin {
  return {
    postcssPlugin: "aquarium-css-properties",
    Once(root, { AtRule }) {
      const tokens = new Set(Object.keys(readTokens(uiJson).light));
      const rename = (name: string) =>
        name.startsWith(PREFIX) || tokens.has(name.slice(2)) ? name : `${PREFIX}${name.slice(2)}`;
      const values = (value: string) =>
        value.replace(/var\(\s*(--[\w-]+)/g, (_, name: string) => `var(${rename(name)}`);
      const media = (rule: Rule) =>
        new AtRule({ name: "media", params: "(prefers-color-scheme: dark)", nodes: [rule] });
      root.walkRules((rule) => {
        // The copies for the device are walked too; they name no dark mode of the account any more.
        if (withoutThemeSwitches(rule)) {
          repeatForTheDevice(rule, media);
        }
      });
      root.walkAtRules("media", followTheAccount);
      root.walkDecls((declaration) => {
        if (declaration.prop.startsWith("--")) {
          declaration.prop = rename(declaration.prop);
        }
        declaration.value = values(declaration.value);
      });
      root.walkAtRules("property", (atRule: AtRule) => {
        atRule.params = rename(atRule.params.trim());
      });
    },
  };
}

function withoutThemeSwitches(rule: Rule): boolean {
  const selectors = rule.selectors.filter((selector) => !THEME_SWITCHES.test(selector));
  if (selectors.length === 0) {
    rule.remove();
    return false;
  }
  if (selectors.length < rule.selectors.length) {
    rule.selectors = selectors;
  }
  return true;
}

// A rule of a dark device's media query, other than the copies above: on the device only without the account's light,
// and a copy for the account's dark mode right after the query.
function followTheAccount(media: AtRule): void {
  if (!DEVICE_DARK_MEDIA.test(media.params.trim())) {
    return;
  }
  const copies: Rule[] = [];
  media.each((node) => {
    if (
      node.type !== "rule" ||
      node.selectors.every((selector) => selector.startsWith(DEVICE_DARK))
    ) {
      return;
    }
    copies.push(
      node.clone({ selectors: node.selectors.map((selector) => within(selector, ACCOUNT_DARK)) }),
    );
    node.selectors = node.selectors.map((selector) => within(selector, DEVICE_DARK));
  });
  media.after(copies);
}

/** The selector below the given root: `:root` or `html` at its start become that root. */
function within(selector: string, root: string): string {
  return /^(:root|html)\b/.test(selector)
    ? selector.replace(/^(:root|html)/, root)
    : `${root} ${selector}`;
}

// The copy for the device lies right after the rule, so that it wins over the same rules as the rule does.
function repeatForTheDevice(rule: Rule, media: (rule: Rule) => AtRule): void {
  const selectors = rule.selectors
    .filter((selector) => DARK.test(selector))
    .map((selector) => selector.replace(DARK, DEVICE_DARK));
  if (selectors.length > 0) {
    rule.after(media(rule.clone({ selectors })));
  }
}
