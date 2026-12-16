<!-- Tabler documentation, @tabler/core@1.8.2 (commit b040224aced2), https://docs.tabler.io/ui/base/colors.md as built from that commit. MIT licence, see LICENSE in this folder. Copied unchanged; replaced as a whole with the next version. -->

> **In Aquarium:** Only the theme colours exist (`primary`, `secondary`, `success`, `info`, `warning`, `danger`, `light`, `dark`), from the tokens of `ui.json`; the named colours (`blue`, `azure`, …) are not compiled.

# Colors

> The Tabler color palette with base colors, light variants, neutral fills, the gray scale and social brand colors, each with background and text utilities.

The Tabler color palette, with base and light shades, the gray scale and social brand colors.

Source: https://docs.tabler.io/ui/base/colors

---

## Base colors

The palette has the following base colors. Each one has `bg-*` and `text-*` utilities, and the components use the same names for their color variants.

| Color | CSS variable | Hex |
| --- | --- | --- |
| Blue | `--tblr-blue` | `#066fd1` |
| Azure | `--tblr-azure` | `#1877bd` |
| Indigo | `--tblr-indigo` | `#4263eb` |
| Purple | `--tblr-purple` | `#ae3ec9` |
| Pink | `--tblr-pink` | `#d3306a` |
| Red | `--tblr-red` | `#d33637` |
| Orange | `--tblr-orange` | `#c14e00` |
| Yellow | `--tblr-yellow` | `#f59f00` |
| Lime | `--tblr-lime` | `#4d7f00` |
| Green | `--tblr-green` | `#008424` |
| Teal | `--tblr-teal` | `#00825d` |
| Cyan | `--tblr-cyan` | `#017d90` |

## Light colors

Every base color also has a light shade with the `-lt` suffix. It works as a background for text or an icon in the base color.

| Color | CSS variable | Hex |
| --- | --- | --- |
| Blue Light | `--tblr-blue-lt` | `#066fd1` |
| Azure Light | `--tblr-azure-lt` | `#1877bd` |
| Indigo Light | `--tblr-indigo-lt` | `#4263eb` |
| Purple Light | `--tblr-purple-lt` | `#ae3ec9` |
| Pink Light | `--tblr-pink-lt` | `#d3306a` |
| Red Light | `--tblr-red-lt` | `#d33637` |
| Orange Light | `--tblr-orange-lt` | `#c14e00` |
| Yellow Light | `--tblr-yellow-lt` | `#f59f00` |
| Lime Light | `--tblr-lime-lt` | `#4d7f00` |
| Green Light | `--tblr-green-lt` | `#008424` |
| Teal Light | `--tblr-teal-lt` | `#00825d` |
| Cyan Light | `--tblr-cyan-lt` | `#017d90` |

## Text colors

A base color is picked to work as a background, so it can be too light for text. Every base and theme color has a darker shade for text in the `--tblr-{color}-text` variable. The `text-*` and `link-*` utilities use it, and so does the text inside a `bg-*-lt` background. In dark mode the shade is lighter than the color.

```html
<div class="d-flex flex-wrap align-items-center gap-3">
  <span class="text-green">text-green</span>
  <span class="text-yellow">text-yellow</span>
  <a href="#" class="link-azure">link-azure</a>
  <span class="bg-green-lt px-2 py-1 rounded">bg-green-lt</span>
  <span class="bg-yellow-lt px-2 py-1 rounded">bg-yellow-lt</span>
</div>
```

For text on a solid color, use the `--tblr-{color}-fg` variable or the `text-*-fg` utility. The browser works it out from the color: light text on every color where it reaches a 3:1 contrast ratio, and dark text on a brighter color such as `yellow`.

```html
<div class="d-flex flex-wrap gap-2">
  <span class="bg-blue text-blue-fg px-2 py-1 rounded">text-blue-fg</span>
  <span class="bg-green text-green-fg px-2 py-1 rounded">text-green-fg</span>
  <span class="bg-yellow text-yellow-fg px-2 py-1 rounded">text-yellow-fg</span>
</div>
```

The browser works out both colors from the base color. When you change a color with a CSS variable on the root element, its `-fg` color and its text shade follow:

```css
:root {
  --tblr-primary: #e11d48;
}
```

When you change a color on another element, set `--tblr-{color}-fg` and `--tblr-{color}-text` there as well.

### Status colors

The `warning` color is darker than `yellow`, so it carries light text. Use `bg-warning` for a state, and `bg-yellow` when you only need the color. The `success` color is the same as `green`.

```html
<div class="d-flex flex-wrap gap-2">
  <span class="bg-success text-success-fg px-2 py-1 rounded">bg-success</span>
  <span class="bg-warning text-warning-fg px-2 py-1 rounded">bg-warning</span>
  <span class="bg-yellow text-yellow-fg px-2 py-1 rounded">bg-yellow</span>
</div>
```

## Fill colors

Fills are background tints for controls and small surfaces. They are the text color over a transparent background, so the same fill reads the same on the page, a card, a dropdown or a modal, in both color modes. Use them from the strongest to the faintest:

- `--tblr-fill-primary` (16%) for the inactive track of a slider and other strong neutral shapes. `--tblr-fill` is an alias for it.
- `--tblr-fill-secondary` (8%) for progress tracks and the hover state of neutral badges.
- `--tblr-fill-tertiary` (4% in light mode, 6% in dark) for neutral badges, avatars and the hover state of quiet controls. `--tblr-hover-bg` points at it.
- `--tblr-fill-quaternary` (2%) for faint section backgrounds.

```html
<div class="row g-3">
  <div class="col-6 col-md-3">
    <div class="bg-fill-primary p-4 rounded">bg-fill-primary</div>
  </div>
  <div class="col-6 col-md-3">
    <div class="bg-fill-secondary p-4 rounded">bg-fill-secondary</div>
  </div>
  <div class="col-6 col-md-3">
    <div class="bg-fill-tertiary p-4 rounded">bg-fill-tertiary</div>
  </div>
  <div class="col-6 col-md-3">
    <div class="bg-fill-quaternary p-4 rounded">bg-fill-quaternary</div>
  </div>
</div>
```

## Native controls

The root element sets `accent-color` to `--tblr-primary`, so native controls without Tabler classes, such as a bare checkbox, radio, range input or `<progress>`, use the primary color. They follow theme changes as well. To use another color for one control or a part of the page, set `accent-color` there.

```html
<div class="d-flex flex-wrap align-items-center gap-3">
  <input type="checkbox" checked aria-label="Native checkbox" />
  <input type="radio" checked aria-label="Native radio" />
  <input type="range" aria-label="Native range" />
  <progress value="60" max="100">60%</progress>
</div>
```

## Gray palette

The gray scale is used for backgrounds, borders and muted text. Tabler ships several gray palettes and switches between them with `data-bs-theme-base`; see [theme base colors](/ui/plugins/theme-base-colors).

| Color | CSS variable |
| --- | --- |
| Gray 50 | `--tblr-gray-50` |
| Gray 100 | `--tblr-gray-100` |
| Gray 200 | `--tblr-gray-200` |
| Gray 300 | `--tblr-gray-300` |
| Gray 400 | `--tblr-gray-400` |
| Gray 500 | `--tblr-gray-500` |
| Gray 600 | `--tblr-gray-600` |
| Gray 700 | `--tblr-gray-700` |
| Gray 800 | `--tblr-gray-800` |
| Gray 900 | `--tblr-gray-900` |
| Gray 950 | `--tblr-gray-950` |

### Gray utilities

Every shade of the gray palette has a background and a text utility, from `50` to `950`. Use `bg-gray-*` for surfaces and `text-gray-*` for muted text, and pick a pair with enough contrast between them.

```html
<div class="bg-gray-100 text-gray-700 p-3 rounded mb-2">Light surface with dark text</div>
<div class="bg-gray-800 text-gray-100 p-3 rounded mb-2">Dark surface with light text</div>
<p class="text-gray-500 mb-0">Muted paragraph with text-gray-500</p>
```

## Social colors

The brand colors of popular services are available too, for social buttons and icons.

| Color | CSS variable |
| --- | --- |
| Facebook | `--tblr-facebook` |
| Twitter | `--tblr-twitter` |
| X | `--tblr-x` |
| Linkedin | `--tblr-linkedin` |
| Google | `--tblr-google` |
| Youtube | `--tblr-youtube` |
| Vimeo | `--tblr-vimeo` |
| Dribbble | `--tblr-dribbble` |
| Github | `--tblr-github` |
| Instagram | `--tblr-instagram` |
| Pinterest | `--tblr-pinterest` |
| VK | `--tblr-vk` |
| RSS | `--tblr-rss` |
| Flickr | `--tblr-flickr` |
| Bitbucket | `--tblr-bitbucket` |
| Tabler | `--tblr-tabler` |

## Accessibility

- A color name is not a meaning. `text-red` looks like an error to most users, but a screen reader announces nothing, so keep the meaning in the text.
- Body text needs a contrast ratio of at least 4.5:1, and large text at least 3:1. The lighter `-lt` variants are backgrounds for dark text, not text colors. The [Color contrast](https://preview.tabler.io/colors-contrast.html) page shows the ratio of every pairing.
- Check both color modes. A pair that passes in light can fail in dark, and Tabler switches many tokens with `light-dark()`.
- The social colors are brand colors. They are picked to be recognizable, not readable - do not use them for text on a white background without checking.
- Never separate two states by hue alone. Add a label, an icon, or a shape.
