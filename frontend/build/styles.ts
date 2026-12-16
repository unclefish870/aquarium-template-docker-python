// How the stylesheet is built (UI-06, UI-11): the Sass of src/styles on two kinds of modules that are not its files,
//
//   aquarium:tokens   the design tokens of ui.json (tokens.ts)
//   pkg:@tabler/core  Tabler's Sass, with its own Bootstrap 5.3, as Sass modules (src/styles/_tabler.scss)
//
// and one step on the CSS that Sass writes, for every stylesheet of the build (cssProperties). Dart Sass's
// deprecation warnings stay silent for Tabler's sources only (quietDeps: they are dependencies); the program's own Sass
// builds without any. The canonical URL of the tokens is ui.json itself, so that the dev server builds the stylesheet
// again when the file changes.
import { pathToFileURL } from "node:url";
import type { AtRule, Plugin, Root, Rule } from "postcss";
import { type Importer, NodePackageImporter } from "sass";
import { OPTIONAL, readTokens, tokensModule } from "./tokens.ts";

const TOKENS = "aquarium:tokens";

// The prefix of every custom property that is not a token (STK-06): Bootstrap's, which BootstrapVueNext reads too.
export const PREFIX = "--bs-";

// Selectors of Tabler's theme switches, which the template does not use (UI-06): its old class and attribute for the
// color mode and its runtime settings of navbar, base color, primary color, radius and font. The account's theme
// is `data-bs-theme` on <html> alone.
export const THEME_SWITCHES =
  /\.theme-(dark|light)\b|\[data-theme[=\]]|\[data-bs-(navbar-theme|theme-[a-z]+)[=\]]/;

// The breakpoints at which the frame lets a navbar expand: the bar always (`navbar-expand`), the sidebar from `lg` on
// (App.vue). Bootstrap and Tabler write the rules of a navbar for every breakpoint, a sixth of the stylesheet; those
// of the others leave it. A part that expands a navbar at another breakpoint adds it here: the test of the classes
// names a class the stylesheet lacks.
export const NAVBAR_BREAKPOINTS: ReadonlySet<string> = new Set(["lg"]);
const NAVBAR_EXPAND = /\.navbar-expand-([a-z]+)\b/g;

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

function tokenImporter(uiJson: string): Importer<"sync"> {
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
//   ui.json (or an optional one, tokens.ts) nor prefixed gets `--bs-`, where it is set and where it is read.
// - The dark mode applies when the account chose it (`data-bs-theme="dark"` on <html>, set by the pages and the app)
//   and, without a choice, when the device is set to dark: every rule for the account's dark mode is repeated for
//   the device. Bootstrap and Tabler alone do one or the other; the account's "light" wins over a dark device. A rule
//   written only for a dark device (a package's own `prefers-color-scheme`) applies to the account's dark mode as well, and on
//   a dark device only without the account's "light".
// - Tabler's theme switches leave the selectors, and so do the navbars of the breakpoints the frame does not use
//   (NAVBAR_BREAKPOINTS); a rule with nothing else leaves the stylesheet, and a media query left empty too.
// - A part with a color mode of its own (`data-bs-theme` on an element, such as the dark sidebar or a pane of the
//   workbench) works out Tabler's derived properties again: a custom property of :root that reads another one, such as
//   the text color of fields from the body's or the light shade of a color, gets its value there once, with the
//   page's colors, and the part would inherit them. Each such declaration is repeated for `[data-bs-theme]` right
//   after its rule, unless a rule of one color mode sets the property itself.
export function cssProperties(uiJson: string): Plugin {
  return {
    postcssPlugin: "aquarium-css-properties",
    Once(root, { AtRule }) {
      // The optional tokens keep their name where ui.json leaves them out, so that adding one later applies.
      const tokens = new Set([...Object.keys(readTokens(uiJson).light), ...OPTIONAL]);
      const rename = (name: string) =>
        name.startsWith(PREFIX) || tokens.has(name.slice(2)) ? name : `${PREFIX}${name.slice(2)}`;
      const values = (value: string) =>
        value.replace(/var\(\s*(--[\w-]+)/g, (_, name: string) => `var(${rename(name)}`);
      const media = (rule: Rule) =>
        new AtRule({ name: "media", params: "(prefers-color-scheme: dark)", nodes: [rule] });
      root.walkRules((rule) => {
        // The copies for the device are walked too; they name no dark mode of the account any more.
        if (withoutThemeSwitches(rule) && withoutOtherNavbars(rule)) {
          repeatForTheDevice(rule, media);
        }
      });
      root.walkAtRules("media", (query) => {
        if (query.nodes?.length === 0) {
          query.remove();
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
      workOutAgainInEachColorMode(root);
    },
  };
}

// A rule of the whole page (`:root`, `:host`) at the top of the stylesheet, not one of a media query: a dark device's
// values must not reach a light part.
const PAGE = new Set([":root", ":host"]);
const THEMED = /data-bs-theme/;

function workOutAgainInEachColorMode(root: Root): void {
  const page = (rule: Rule) => rule.selectors.some((selector) => PAGE.has(selector));
  const ownMode = new Set<string>();
  root.walkRules((rule) => {
    if (!page(rule) && rule.selectors.some((selector) => THEMED.test(selector))) {
      rule.each((node) => {
        if (node.type === "decl" && node.prop.startsWith("--")) {
          ownMode.add(node.prop);
        }
      });
    }
  });
  root.each((node) => {
    if (node.type !== "rule" || !page(node)) {
      return;
    }
    const copy = node.clone({ selectors: ["[data-bs-theme]"] });
    copy.each((child) => {
      const derived =
        child.type === "decl" &&
        child.prop.startsWith("--") &&
        child.value.includes("var(") &&
        !ownMode.has(child.prop);
      if (!derived) {
        child.remove();
      }
    });
    if (copy.nodes.length > 0) {
      node.after(copy);
    }
  });
}

function withoutThemeSwitches(rule: Rule): boolean {
  return keepOnly(rule, (selector) => !THEME_SWITCHES.test(selector));
}

function withoutOtherNavbars(rule: Rule): boolean {
  return keepOnly(rule, (selector) =>
    [...selector.matchAll(NAVBAR_EXPAND)].every(([, breakpoint]) =>
      NAVBAR_BREAKPOINTS.has(breakpoint ?? ""),
    ),
  );
}

/** Keeps the selectors of the rule that `kept` accepts; without any, the rule goes: `false`. */
function keepOnly(rule: Rule, kept: (selector: string) => boolean): boolean {
  const selectors = rule.selectors.filter(kept);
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
  return /^(?::root|html)\b/.test(selector)
    ? selector.replace(/^(?::root|html)/, root)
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
