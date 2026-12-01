# Guide: the design phase and the tokens

How the design phase of PLN-16 is done well, and how a look becomes tokens in `config/frontend/ui.json`. This guide is
not a rule set: PLN-16, UI-11, UI-12 and UI-14 decide, the guide shows how.

## 1. What the design phase decides

Only the look: colours of both schemes, fonts, radius, shadows, density, the frame's colours, the motion's character,
the program's icon, and which building blocks of the interface stay. It does not decide components, layouts or
behaviour: those are the package's, the same in every direction. A direction is therefore mainly a token set, and the
package makes it visible everywhere at once.

## 2. Before the directions: what the program is

Take from the requirements and the conversation, and say it back in three lines:

- **Subject:** what the program is about (household accounts, a photo archive, a club's member list, a tool for a
  workshop).
- **Users:** who opens it, how often, where (a parent on a phone in the evening, one person at a desk daily, a team on
  a wall screen).
- **Feeling:** the one impression in the first seconds (calm, trustworthy, quick, friendly, precise).

The directions grow out of these three, never out of a house style. Two traps pull every generated design to the
same place; avoid both unless the user asks for one of them:

- the generic admin look: indigo or default blue accent, grey everywhere, a uniform radius and the same soft shadow
  under every card;
- its fashionable opposite: warm cream with a terracotta accent, a serif display font on a tool, dark mode as a sign
  of quality.

A direction you would produce for any program has not been derived. Change what makes it generic and say what you
changed.

## 3. Directions, a model, a finished design

**No model: two or three directions**, as equals and without a recommendation (PRI-09). Make them differ in
substance, not in one shade: for example a calm one with cool neutrals and one quiet accent, a warm and friendly one
with rounder shapes and a livelier palette, a precise one with high contrast and a monospaced face for figures. For
each, write `playground/design/<direction>/README.md`:

- the idea in two sentences, tied to subject, users and feeling;
- the palette: background, surface, border, text, muted, the accent and the four state colours, for light and dark;
- the fonts and why they fit; the radius and shadow character; how much motion;
- the sidebar and bar: dark, light or in the accent's family;
- what the user should look at to judge it.

**A model** (another program, a screenshot, a brand): one direction close to it. Take its colours from the image or
the page, its fonts or the nearest free ones, its radius, density and shadows; name every place where you had to
leave it (§6).

**A finished design** (drafts, a style guide, a mockup, a prototype from another tool): one faithful rebuild. Read it
completely: every colour value, the type scale and weights, spacing, radius, shadows, the states of buttons and
fields, both schemes if it has them. A screenshot is read as an image; an HTML or CSS prototype by its values. What
the design does not say (often the dark scheme, the state colours, disabled controls) is proposed by you and marked
as proposed. With a conversion that keeps the old look, the old interface's screenshots are the finished design
(CNV-03).

## 4. Writing a direction as tokens

Start from the template's `ui.json`, copy it to `playground/design/<direction>/ui.json`, and change values; never
remove a required token.

| Token group | What to decide |
| --- | --- |
| `color-text`, `color-muted`, `color-heading` | text and secondary text; headings may be darker or in the accent's family |
| `color-background`, `color-surface`, `color-border`, `color-control` | the page, cards and fields, their edges; three surfaces that are told apart without shadows |
| `color-accent`, `color-accent-text`, `color-focus` | the one colour of action and choice; the text on it; the focus ring |
| `color-ok`, `color-info`, `color-warning`, `color-error` | the states; each must also work as text |
| `color-sidebar-*` (all seven or none), `color-header-background`, `color-icon` | the frame |
| `color-palette-1` … `-8` | avatars, tags and chart series: eight colours that differ in hue and keep 4.5:1 against the accent's text colour |
| `font`, `font-heading`, `font-mono` | body, headings, code and figures |
| `font-size`, `line-height`, `space`, `radius*`, `line`, `outline`, `shadow*` | density and shape |
| `duration*`, `ease-spring`, `lift`, `press`, `glass-*`, `dot-gap`, `stack-step` | the character of motion and the modern layer |

- Colours are `#rrggbb`. Light values in `tokens`, dark ones in `dark`; a colour missing in `dark` keeps its light
  value, which is rarely right for surfaces and text.
- Neutrals take the temperature of the accent: a cool accent with cool greys, a warm one with warm greys.
- One accent. The state colours are signals, not decoration; they stay recognisable (green, blue, amber, red) and
  differ from the accent.
- The dark scheme is not the light one inverted: surfaces get lighter as they rise (background, then surface, then
  menus), the accent gets lighter to keep its contrast, shadows matter less than borders.
- Restraint: the accent on the primary action, the selected view, links and focus; everything else neutral.

## 5. Contrast and the checks

The start check and the build refuse a token set whose pairs fall short (UI-11). Check before showing a direction:

| Pair | At least |
| --- | --- |
| `color-text` on background and surface | 4.5:1 |
| each theme colour (`color-accent`, `-muted`, `-ok`, `-info`, `-warning`, `-error`) as text on background, surface and its own light shade | 4.5:1 |
| `color-accent-text` on each theme colour and on each `color-palette-*` | 4.5:1 |
| `color-control` (the edges of fields) and `color-focus` on background and surface | 3:1 |
| each `color-palette-*` on the surface (chart series) | 3:1 |
| `color-heading` on background and surface | 4.5:1 |
| sidebar text, muted and active on the sidebar; active on its active background | 4.5:1 |
| `color-sidebar-focus` on both sidebar backgrounds | 3:1 |
| `color-text` and `color-muted` on the bar; `color-control` and `color-focus` on it | 4.5:1; 3:1 |
| `color-icon` on background and surface | 3:1 |

Each pair is checked in both schemes (`src/app/entrypoints/web/theme.py`, `CHECKED`); a pair whose optional token is
missing is skipped. `color-border` is decoration and not checked: a field's edge is `color-control`.

How to fix a pair: change the colour's lightness, keep its hue. A light accent that fails as text on white is made
darker; a dark one that fails on the dark surface is made lighter in `dark`. Never lower a ratio to keep a colour.

Where WCAG passes but APCA (shown beside every pair in the workbench) stays below what the text needs, make that text
larger or heavier, not the ratio lower (UI-14).

Then on the running dev server: the workbench's token and contrast tables, every section in both schemes, the frame
in small; later the browser tests measure every text as drawn, the focus rings and the disabled controls.

## 6. Fonts

- Geist and Geist Mono are only the template's default. Ask which fonts the program uses; the model's fonts or the
  default are the usual answers.
- Another font: free licence (OFL, Apache-2.0, MIT; LIC-02), self-hosted from its npm package (Fontsource,
  `@fontsource-variable/<name>` when a variable one exists), added with `npm install --save-exact` (STK-06), only the
  character sets the UI languages need (Latin for English and German), `@font-face` in `src/styles/_fonts.scss` like
  Geist's, named in `font`, `font-heading` or `font-mono` with a system fallback, shown in the workbench's typography
  section. The old font's `@font-face` and package go.
- A commercial font of a model becomes the closest free one of the same kind, told and recorded.
- Figures in tables and counters read best in tabular numbers (`font-variant-numeric: tabular-nums`) or the mono
  font.

## 7. Showing the directions

1. Start the dev server: `scripts/dev scripts/vue.py dev`; set up the first account with the code from its log.
2. For a direction, copy its tokens over the sample: `cp playground/design/<direction>/ui.json
   config/frontend/ui.json`. The dev server builds the stylesheet again; reload the page.
3. Let the user click through what already exists: the frame and the side panel, the status page, jobs, schedules,
   the account, the administration, the sign-in island, and the workbench with every component, in light, dark and at
   a phone's width. These are the parts the program's own screens will be made of.
4. Take screenshots of the same pages in every direction with Playwright into `playground/design/<direction>/`, so
   the directions can be compared side by side.
5. After showing, put the sample tokens back (`git checkout config/frontend/ui.json`) until one direction is chosen;
   the playground topic is committed on its own (PLN-20).

## 8. Where a rule wins

A rule may stand between the model and the rebuild. Take the nearest allowed solution, tell the user in one sentence
with the reason, and write it into `records/design/`:

| Model has | Here |
| --- | --- |
| a colour that falls below its contrast | the same hue, lighter or darker until it passes |
| an icon set of its own | the most similar Lucide icon for each |
| a web font from a service, a commercial font | a self-hosted free font of the same kind |
| an effect with a `data:` image or an inline style | the modern layer's way, or CSS on tokens in a partial |
| motion that ignores reduced motion | the same motion, off with reduced motion |
| a layout Tabler does not have | the frame stays; inside it CSS grid on tokens |
| colour as the only signal | colour plus words or an icon |

## 9. Finishing the phase

1. The user chooses a direction (or accepts the rebuild) and agrees every colour and font, the sidebar, the bar,
   the icons, the borders and the headings included.
2. Its tokens become `config/frontend/ui.json`; the program's icon `config/frontend/icon.svg` is drawn from the same
   design (with `installable-app`, `scripts/dev python scripts/app_icons.py` draws the app icons in
   `config/frontend/app-icons/` from it).
3. The workbench is checked with the new tokens: tables, contrast, every section in both schemes; the screenshots of
   the browser tests are written anew, looked at and committed with the step.
4. `records/design/` holds the directions or the model with screenshots, the choice and its reason, and every place
   where a rule won (§8).
5. The building blocks of the interface the design needs are confirmed (`sortable`, `dashboard`, `panes`, BLK-04).
6. The playground topic is deleted in its own commit; then the first screen is built.

## 10. Changing the look later

A later change of the look is a change of tokens, never of components or partials: change `ui.json`, check the
contrast and the workbench, write the screenshots anew and look at every one before the commit. A change that a token
cannot express is a design decision: the user decides, and it goes through STK-06.
