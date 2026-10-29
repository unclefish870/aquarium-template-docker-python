// No data: addresses in the built stylesheets (SEC-08): the CSP allows images only from the program itself. Bootstrap
// draws its check marks, arrows and close buttons as data: images whose colours Sass fills in from the tokens; this
// plugin writes every one into a file of its own with a hashed name and points the stylesheet at it. A data: address
// of a type it does not know stops the build. The dev server keeps them; its CSP allows data: images (UI-10).
import type { Plugin } from "vite";

// url("data:…"), url('data:…') or url(data:…). Bootstrap's SVGs hold the other kind of quote inside, the minified
// Swagger UI escapes the same kind (\").
const DATA_URL =
  /url\(\s*(?:"data:((?:[^"\\]|\\.)*)"|'data:((?:[^'\\]|\\.)*)'|data:([^)\s]*))\s*\)/g;
const ESCAPE = /\\(.)/g;
const EXTENSIONS: Record<string, string> = {
  "image/svg+xml": "svg",
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/gif": "gif",
  "image/webp": "webp",
};

export interface DataUrl {
  type: string;
  content: Buffer;
}

// The part after "data:": a type, parameters such as ";base64", a comma and the content.
export function decodeDataUrl(address: string): DataUrl {
  const comma = address.indexOf(",");
  const [type = "", ...parameters] = address.slice(0, comma).split(";");
  if (comma < 0 || !(type.trim() in EXTENSIONS)) {
    throw new Error(
      `data-urls: the stylesheet holds a data: address of type "${type}", which the CSP refuses`,
    );
  }
  const data = address.slice(comma + 1).replace(ESCAPE, "$1");
  const content = parameters.includes("base64")
    ? Buffer.from(data, "base64")
    : Buffer.from(decodeURIComponent(data), "utf-8");
  return { type: type.trim(), content };
}

export function replaceDataUrls(css: string, file: (image: DataUrl) => string): string {
  return css.replace(DATA_URL, (_match, ...addresses: (string | undefined)[]) => {
    const address = addresses.slice(0, 3).find((part) => part !== undefined) ?? "";
    return `url("${file(decodeDataUrl(address))}")`;
  });
}

/**
 * The name of an image of the stylesheet `stylesheet`, before Vite adds the hash: named after the stylesheet, so that
 * the images of Swagger UI's stylesheet match "swagger-*" as its own files do, wherever the build leaves those out.
 */
export function imageName(stylesheet: string, type: string): string {
  const file = stylesheet.split("/").pop() ?? "";
  const stem = file.replace(/\.[^.]*$/, "").split("-")[0] || "image";
  return `${stem}-image.${EXTENSIONS[type]}`;
}

export function dataUrlsToFiles(): Plugin {
  let base = "/";
  return {
    name: "aquarium:data-urls",
    apply: "build",
    enforce: "post",
    configResolved(config) {
      base = config.base;
    },
    generateBundle(_options, bundle) {
      for (const asset of Object.values(bundle)) {
        if (asset.type !== "asset" || !asset.fileName.endsWith(".css")) {
          continue;
        }
        const css =
          typeof asset.source === "string" ? asset.source : new TextDecoder().decode(asset.source);
        asset.source = replaceDataUrls(css, (image) => {
          const reference = this.emitFile({
            type: "asset",
            name: imageName(asset.fileName, image.type),
            source: image.content,
          });
          return `${base}${this.getFileName(reference)}`;
        });
      }
    },
  };
}
