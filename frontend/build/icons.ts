// icons.svg for the Django pages (UI-03, UI-14): one <symbol> per Lucide icon that a template names with
// {% icon "name" %}, drawn from @lucide/vue, the same icons the Vue app uses as components. The build emits it with a
// hashed name into Vite's manifest, the dev server answers it at <base>icons.svg. A name Lucide does not have stops
// the build.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";

export const ICONS = "icons.svg";
const TAG = /\{%\s*icon\s+["']([^"']*)["']/g;
const NAME = /^[a-z0-9]+(-[a-z0-9]+)*$/;
// Lucide's own attributes of every icon (@lucide/vue, defaultAttributes).
const SYMBOL =
  'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"';

type IconNode = [string, Record<string, string | number>][];

export function iconNames(templates: string): string[] {
  const names = new Set<string>();
  for (const entry of readdirSync(templates, { recursive: true, withFileTypes: true })) {
    if (entry.isFile() && entry.name.endsWith(".html")) {
      const text = readFileSync(join(entry.parentPath, entry.name), "utf-8");
      for (const [, name = ""] of text.matchAll(TAG)) {
        names.add(name);
      }
    }
  }
  return [...names].sort();
}

async function iconNode(name: string): Promise<IconNode> {
  if (!NAME.test(name)) {
    throw new Error(`icons: "${name}" is no icon name`);
  }
  try {
    const icon = (await import(`@lucide/vue/dist/esm/icons/${name}.mjs`)) as {
      __iconData: { node: IconNode };
    };
    return icon.__iconData.node;
  } catch {
    throw new Error(`icons: Lucide has no icon "${name}" (https://lucide.dev/icons/)`);
  }
}

function escape(value: string | number): string {
  return String(value).replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
}

export async function sprite(names: string[]): Promise<string> {
  const symbols = await Promise.all(
    names.map(async (name) => {
      const children = (await iconNode(name)).map(([tag, attributes]) => {
        const values = Object.entries(attributes)
          .filter(([key]) => key !== "key")
          .map(([key, value]) => ` ${key}="${escape(value)}"`);
        return `<${tag}${values.join("")}/>`;
      });
      return `<symbol id="${name}" ${SYMBOL}>${children.join("")}</symbol>`;
    }),
  );
  return `<svg xmlns="http://www.w3.org/2000/svg">\n${symbols.join("\n")}\n</svg>\n`;
}

export function iconSprite(templates: string): Plugin {
  let base = "/";
  return {
    name: "aquarium:icons",
    configResolved(config) {
      base = config.base;
    },
    async generateBundle() {
      this.emitFile({
        type: "asset",
        name: ICONS,
        originalFileName: ICONS,
        source: await sprite(iconNames(templates)),
      });
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        if (request.url?.split("?")[0] !== `${base}${ICONS}`) {
          next();
          return;
        }
        sprite(iconNames(templates)).then((svg) => {
          response.setHeader("Content-Type", "image/svg+xml");
          response.end(svg);
        }, next);
      });
    },
  };
}
