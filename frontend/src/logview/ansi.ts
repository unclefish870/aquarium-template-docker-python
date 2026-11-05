// The colours of a tool's output (block logview, STK-02): ansi_up reads the escape codes, and its HTML is turned into
// pieces of text with classes. Nothing goes into the page as markup, and nothing as an inline style, which
// the CSP refuses (SEC-08): every colour is rounded to one of the eight terminal colours, whose classes logview.scss
// maps to the tokens of ui.json, so that the contrast holds in light and dark (UI-14).
import { AnsiUp } from "ansi_up";

/** A piece of one line with the classes of its colour and emphasis. */
export interface Segment {
  text: string;
  classes: readonly string[];
}

// The eight colours as ansi_up draws them, normal and bright; the bright ones show as the normal ones.
const COLOURS: readonly (readonly [string, readonly number[]])[] = [
  ["black", [0, 0, 0]],
  ["red", [187, 0, 0]],
  ["green", [0, 187, 0]],
  ["yellow", [187, 187, 0]],
  ["blue", [0, 0, 187]],
  ["magenta", [187, 0, 187]],
  ["cyan", [0, 187, 187]],
  ["white", [255, 255, 255]],
  ["black", [85, 85, 85]],
  ["red", [255, 85, 85]],
  ["green", [0, 255, 0]],
  ["yellow", [255, 255, 85]],
  ["blue", [85, 85, 255]],
  ["magenta", [255, 85, 255]],
  ["cyan", [85, 255, 255]],
  ["white", [255, 255, 255]],
];

// What ansi_up writes as a style, and the class that says the same.
const EMPHASIS: Readonly<Record<string, string>> = {
  "font-weight:bold": "ansi-bold",
  "opacity:0.7": "ansi-faint",
  "font-style:italic": "ansi-italic",
  "text-decoration:underline": "ansi-underline",
};

const RGB = /^(color|background-color):rgb\((\d+),(\d+),(\d+)\)$/;

// One piece of ansi_up's HTML: a span with its style and class, a link, or plain text; ansi_up writes nothing else
// and never nests them. They are read with this pattern, not with DOMParser: Chrome reports every style attribute
// of a parsed document as a violation of the CSP, even of a document that is never shown.
const PIECE =
  /<span(?: style="([^"]*)")?(?: class="([^"]*)")?>([^<]*)<\/span>|<a href="[^"]*">([^<]*)<\/a>|([^<]+)/g;

// What ansi_up escapes, back to the characters.
const ESCAPED: Readonly<Record<string, string>> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#x27;": "'",
};

/** A text of ansi_up with its escaped characters back. */
function unescaped(text: string): string {
  return text.replace(/&(amp|lt|gt|quot|#x27);/g, (entity) => ESCAPED[entity] ?? entity);
}

/** The terminal colour nearest to an RGB colour. */
export function nearest(rgb: readonly number[]): string {
  let best = "white";
  let distance = Number.POSITIVE_INFINITY;
  for (const [name, colour] of COLOURS) {
    const d = colour.reduce((sum, value, index) => sum + (value - (rgb[index] ?? 0)) ** 2, 0);
    if (d < distance) {
      best = name;
      distance = d;
    }
  }
  return best;
}

/** The classes of one span of ansi_up: its own, and those its styles stand for. */
function classesOf(names: string, styles: string): string[] {
  const classes = names
    .split(" ")
    .filter((name) => name !== "")
    .map((name) => name.replace("ansi-bright-", "ansi-"));
  for (const style of styles.split(";")) {
    const found = RGB.exec(style);
    if (found !== null) {
      const colour = nearest([Number(found[2]), Number(found[3]), Number(found[4])]);
      classes.push(`ansi-${colour}-${found[1] === "color" ? "fg" : "bg"}`);
    } else if (EMPHASIS[style] !== undefined) {
      classes.push(EMPHASIS[style]);
    }
  }
  return classes;
}

/**
 * Reads the lines of one output in order: a colour set on one line goes on in the next ones until it is reset, as in
 * a terminal. Each call gives the pieces of the next line.
 */
export function createReader(): (line: string) => Segment[] {
  const parser = new AnsiUp();
  return (line) =>
    [...parser.ansi_to_html(line).matchAll(PIECE)]
      .map(([, styles, names, span, link, plain]) => ({
        text: unescaped(span ?? link ?? plain ?? ""),
        classes: span === undefined ? [] : classesOf(names ?? "", styles ?? ""),
      }))
      .filter((segment) => segment.text !== "");
}
