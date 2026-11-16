// The base path below a reverse proxy (SEC-07): one build serves every path. Vite builds with a relative base, so that
// the scripts find each other and the stylesheets their fonts and images relative to themselves. The app's page,
// index.html, is served at every address below /app/, where a relative address would point elsewhere; it names its
// files and the program's own addresses below a placeholder, which Django replaces with the request's base path
// (src/app/entrypoints/web/vue_app_views.py, BASE_PLACEHOLDER in assets.py). The dev server keeps its absolute base.
import type { Plugin, UserConfig } from "vite";

/** Where index.html names the root of the program; the same as BASE_PLACEHOLDER of assets.py. */
export const PLACEHOLDER = "/__aquarium_base__/";
// An address at the root of the host in an attribute of the page: not `//…` (another host), not the placeholder.
const ROOT = /(\s(?:href|src)=")\/(?!\/|__aquarium_base__\/)/g;

type RenderBuiltUrl = NonNullable<NonNullable<UserConfig["experimental"]>["renderBuiltUrl"]>;

/** The address of a built file: in the page below the placeholder and `served`, elsewhere relative to its file. */
export function builtUrls(served: string): RenderBuiltUrl {
  return (file, { hostType }) =>
    hostType === "html" ? `${PLACEHOLDER}${served}${file}` : { relative: true };
}

/** In the built page, every address at the root of the host goes below the placeholder: icon, manifest, icons. */
export function basePlaceholder(): Plugin {
  return {
    name: "aquarium-base-placeholder",
    apply: "build",
    transformIndexHtml: {
      order: "post",
      handler: (html) => belowPlaceholder(html),
    },
  };
}

/** The page with its root addresses below the placeholder. */
export function belowPlaceholder(html: string): string {
  return html.replace(ROOT, `$1${PLACEHOLDER}`);
}
