---
name: aquarium-ui
description: "How an Aquarium program looks and is used: Tabler's parts through Sass, the template's components and BootstrapVueNext, which part shows what, the frame and the page header, custom styles in Sass partials on tokens, the theme in ui.json with both color schemes, the modern layer, motion, icons, texts on screen, the workbench, the status page, accessibility with measured contrast and focus, and the design phase with its directions. Use when: a screen, a card, a list's look, a dialog's look, a form's layout, an icon, a color, a font, an effect or a text on screen is designed, built or changed, a component is added, the workbench or a screenshot test fails, or the design phase runs. Not for: state, data, routing, form logic and the code of views (aquarium-frontend), the commands behind a button (aquarium-backend)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-ui

How the interface looks and how people use it. The look has one source, `config/frontend/ui.json`; Tabler's parts give
the shapes, BootstrapVueNext the behavior, the template's components wrap both, and every visible tool is proven in the
workbench (UI-06, UI-07, UI-11, UI-12). A view is put together from these parts; it does not style itself.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The code of views, state and forms is in `aquarium-frontend`; the tools and their
rules of use in `aquarium-stack` (STK-02, STK-04); the design phase as a step of planning in `aquarium-planning`
(PLN-16), how it is done here (§8).

## 1. Where the look comes from

| Layer | Place | Change it |
| --- | --- | --- |
| tokens: colors in both schemes, fonts, sizes, radius, shadows, motion, effects | `config/frontend/ui.json` | only here, for every change of the look |
| Tabler's Sass settings and custom properties from the tokens | `src/styles/_config.scss`, `_properties.scss`, `build/tokens.ts` | never for a design; they map tokens |
| Tabler's approved parts | `src/styles/_tabler.scss` | one line per new part, by STK-06 (§5) |
| the kept utilities: spacing, alignment, grid | `src/styles/_utilities.scss` | never |
| behavior of interactive parts | BootstrapVueNext | – |
| the template's components | `src/components/`, `src/app/frame/` | a variant by a prop, never a copy (§5) |
| the modern layer: glass, lifting, pressing, shimmer, dot grid, stacked toasts | `src/styles/_modern.scss` | only through its tokens |
| custom styles | one Sass partial per component (§4) | tokens only |
| icons | `@lucide/vue`; `{% icon %}` on Django pages | – |
| the program's icon | `config/frontend/icon.svg` (and `config/frontend/app-icons/` with `installable-app`) | in the design phase |

Paths are below `frontend/` unless they start with `config/`.

## 2. Building a screen

1. **Frame and head.** Every view renders inside the frame (sidebar, bar, footer) and starts with `PageHeader`: one
   `<h1>`, an optional pretitle, the actions in its slot `actions`. Never a `.container`, a navbar or a page title
   of its own.
2. **Body.** Cards in the grid: `row row-cards` (or `row-deck` for equal heights) with `col-*`, `card`, `card-header`
   with `card-title`, `card-body`, `card-footer`. A view reads top to bottom: what matters most first.
3. **Parts.** Take each piece from the table in §3; read its page in `docs/reference/tabler/` before using a part's
   classes. Several buttons in a `btn-list`, badges in a `badge-list`, tags in a `tag-list`.
4. **States.** Loading `SkeletonLines`, empty `EmptyState` with the action that fills it, failed `BAlert`, done
   `notify()` (UI-07); a state is said in words, color only repeats it (UI-14).
5. **Narrow screens.** The grid's breakpoints (`col-12 col-md-6 col-xl-4`); a wide table scrolls in
   `table-responsive` with `v-scrollable`; container queries in a partial where a card itself must adapt. Check at
   390 px wide.
6. **Keyboard and names.** Every action is a `<button>` or a link, reachable by Tab, with a visible focus; an icon-only
   button has `aria-label`, a decorative icon `aria-hidden="true"`; every field a label (UI-14).
7. **Texts.** Short, from the i18n files, in the user's words (§7).
8. **Look at it.** `scripts/dev scripts/vue.py dev`, both schemes, a phone's width, the keyboard alone; then the
   browser tests (§9).

Patterns for the common kinds of view (list, detail, form, overview, settings, a process in steps):
[guide-screens.md](references/guide-screens.md) §1.

## 3. Which part shows what

| To show | Use | Not |
| --- | --- | --- |
| the head of a view | `PageHeader` | a custom `<h1>` or `page-header` markup |
| a figure (count, size, rate) | `StatCard`, a sparkline in its slot `chart` | a card with a big `<span>` |
| a state (job, connection, role, tag) | `StatusBadge`; a changing state beside text `StatusDot` | `badge bg-*`, a colored word |
| nothing there yet | `EmptyState` with icon, title, a line and the action | a blank card, "No data" |
| content still loading | `SkeletonLines` | a spinner |
| facts as name and value | `KeyValueGrid` | a two-column table, a `<dl>` styled by hand |
| what happened, newest first | `TimelineList` | a list with dates |
| a process in order | `StepsBar` | numbered headings |
| a card that needs attention, is new or leads somewhere | `TileCard` | a custom border color, a ribbon by hand |
| accounts | `InitialsAvatar`, `AvatarStack` | pictures |
| a choice from many, or several as chips | `ComboBox` | a long `<select>`, custom chips |
| a value that is code or long text; a diff | `CodeEditor`; `DiffView`, `WordDiff` | `<textarea>`, a custom diff |
| a figure that changes while one watches | `RollingText`, `StatCard` | a jumping number |
| feedback after an action; a question before one | `notify()`; `confirm()` / `runConfirmed` | an alert in the view, a custom modal |
| a modal, dropdown, tooltip, popover, tabs, offcanvas, accordion, progress, pagination | BootstrapVueNext's component | Bootstrap's or Tabler's JavaScript, `data-bs-*` |
| a list or table | `aquarium-frontend` guide-tables | – |
| a chart | `ChartFrame` with ECharts (`src/charts/`) | another chart library |
| a log or a tool's output | `LogView` | `<pre>` with colors |
| uploads and downloads, a list as CSV | `UploadZone`, `DownloadButton`, `ExportButton` | `<input type="file">` alone |
| a date, a time, a color, a range | the native `<input>` | a picker library |
| an order the user decides; tiles the user arranges; two resizable panes | the blocks `sortable`, `dashboard`, `panes` | another drag library |

Every component's rule of use: STK-02. A pattern none of them covers: §5.

## 4. Classes and custom styles

- **Open to every view:** the grid (`row`, `col-*`, `row-cards`, `row-deck`, `g-*`), `card` and its parts, the
  groups `btn-list`, `badge-list`, `avatar-list`, `tag-list`, tables (`table`, `card-table`, `table-vcenter` in
  `table-responsive`), `hr-text`, `kbd`, `markdown` for flowing text, form layout classes, and the utilities for
  spacing (`m*-*`, `p*-*`, `gap-*`), alignment (`d-flex`, `align-items-*`, `justify-content-*`, `text-start`/`-center`
  /`-end`, `ms-auto`) and display.
- **Only inside their component:** Tabler's component classes (`page-*`, `status*`, `empty*`, `steps`, `timeline*`,
  `datagrid*`, `card-status-*`, `card-link`, `ribbon*`, `avatar*`, `bg-*-lt`, `tag*`); `tests/build/classes.test.ts`
  fails otherwise.
- **Not in the stylesheet, so they do nothing:** color, size, weight, border, width and float utilities
  (`text-muted`, `text-secondary`, `fw-bold`, `w-100`, `border-top`, `float-end`, `shadow`), Tabler's named colors
  (`bg-blue`), `ti ti-*`. The class test fails on every class the stylesheet lacks.
- **Custom styles** go into one Sass partial per component, with tokens only (`var(--…)`, never a color, size or
  duration written out), class names that say what the thing is (`invoice-total`, not `big-green`), and plain CSS
  grid and container queries where Tabler has no layout. Never a `<style>` block, a `style` attribute, `:style` for
  the look, or `!important` unless Tabler's own rule has it.
- **Where the partial goes:** a base component's in `src/styles/_<name>.scss` with its `@use` in `site.scss`; a
  module's or block's beside its components (`src/<module>/<module>.scss`), imported by the component that needs it
  and named in the list of stylesheets in `tests/build/classes.test.ts`. Details:
  [guide-screens.md](references/guide-screens.md) §3.

## 5. A pattern the components do not cover

1. **Extend first:** a new look of an existing component is a prop (`tone`, `size`, `simple`, `horizontal`), never
   a second component that copies it.
2. **Tabler first:** find the part in `docs/reference/tabler/`; an approved part is used through the component that
   wraps it. A part not yet loaded comes in by STK-06: its line in `_tabler.scss`, its page in
   `docs/reference/tabler/` (Tabler's `.md` page of the installed version, unchanged, with the head line and the "In
   Aquarium" note the other pages have, and its row in the README), a component of its own that wraps it, its
   classes added to `WRAPPED` in `tests/build/classes.test.ts`.
3. **Then the modern layer or a custom partial** on tokens; only last the smallest maintained tool by STK-06, with an
   ADR. Never a second library for a purpose of the package (STK-05).
4. **Every new component or visible tool** gets a workbench section in the same step (UI-12): its example in both
   schemes, registered in `src/workbench/sections.ts` (a block's in its own folder, between its markers), its texts
   `vue.workbench.section.<id>.title` and `.rule`. And its Vitest test.

Props follow the template's words: `tone: Tone` for a theme color (`src/components/tone.ts`), `label`, `title`,
`subtitle`, `icon: Component` (a Lucide icon), `size`, booleans for variants. Guide §4.

## 6. Theme, tokens and effects

- `ui.json` has `tokens` (every value, light) and `dark` (the colors of the dark scheme). Colors are `#rrggbb`;
  no value may hold `;`, `{`, `}`, `<`, `>` or a backslash. The build (`build/tokens.ts`) and the program's start
  (`entrypoints/web/theme.py`) check names, values and the contrast pairs of UI-11 and refuse an invalid file.
- The frame's tokens are optional; the seven sidebar colors come all or none. `color-icon` colors the icons that
  take their text's color.
- The modern layer changes only through its tokens (`lift`, `press`, `glass-blur`, `glass-opacity`, `dot-gap`,
  `stack-step`, `ease-spring`, `duration-spring`, `duration-shimmer`). Motion follows STK-02: CSS for one element,
  AutoAnimate for lists, motion-v only on the spring, Number-Flow for figures, the View Transitions API between views;
  with reduced motion nothing moves (UI-14).
- Charts take their colors from the tokens (`src/charts/tokens.ts`), never their own palette.
- The dark scheme follows the account's theme and, without one, the device; no part has a scheme of its own.

Token by token, contrast and the checks: [guide-design.md](references/guide-design.md) §4–§5.

## 7. Words on screen

Every text comes from the i18n files (UI-15, `aquarium-frontend` §9). A button says what happens ("Delete schedule",
not "OK"); the message after it uses the same word ("Schedule deleted"); an error says what went wrong and what to
do, without apology; an empty state says what is missing and offers the action; sentence case, no capitals for
labels. The interface calls the people who sign in *users*, never *accounts* (a structural test checks it). The names
of Aquarium's parts are never translated. English texts in American English (DOC-15). Guide-screens §5.

## 8. The design phase

How PLN-16 is carried out:

1. **Take in** the user's wishes, examples and material (`inbox/`); with a conversion, screenshots of the old
   interface. Ask whether a model or a finished design exists, and which fonts.
2. **By case:** no model → two or three directions that differ in substance, each fitting the program's subject,
   users and the feeling it should give, shown as equals without a recommendation (PRI-09); a model → one direction
   close to it; a finished design → one faithful rebuild.
3. **Each direction** is a token file `playground/design/<direction>/ui.json` with a `README.md` (idea, fonts,
   what follows from it). Show it on the running dev server: copy it to `config/frontend/ui.json`, the dev server
   builds the stylesheet again; the user clicks through the frame, the template's views and the workbench in both
   schemes and on a phone; screenshots go to `playground/design/<direction>/`. Put the sample `ui.json` back until a
   direction is chosen.
4. **Rules win** where a model cannot be matched exactly (contrast, CSP, accessibility, Lucide): the nearest allowed
   solution, told and recorded in `records/design/`.
5. **Agree** every color and font with the user, write them into `config/frontend/ui.json` and only there, check the
   workbench and its contrast, confirm the building blocks of the interface, delete the playground topic.

How to derive directions, rebuild a finished design and write tokens: [guide-design.md](references/guide-design.md).

## 9. Checks

| Check | Where | Runs |
| --- | --- | --- |
| every class exists; Tabler's component classes only in their component | `frontend/tests/build/classes.test.ts` | `scripts/dev scripts/vue.py related <file>` |
| Sass on tokens, ordered, no warnings | stylelint, the build | `scripts/dev scripts/vue.py check` |
| tokens valid, contrast of the pairs | `build/tokens.ts`, `theme.py` | the build, the program's start |
| CSP, console, labels, names, colors from `ui.json`, the frame's tokens | `tests/browser/test_interface.py` | browser tests |
| axe on every page, light, dark, phone; focus ring in pixels | `tests/browser/test_accessibility.py` | browser tests |
| contrast of every text as drawn; disabled controls readable; reduced motion | `tests/browser/test_interface.py` | browser tests |
| screenshots of the frame, the islands and every workbench section per architecture | `tests/browser/test_screens.py` | browser tests; `--update-screenshots` after a meant change, looked at before the commit |
| every interface row of STK-02 has a section | `frontend/tests/workbench/workbench.test.ts` | Vitest |

A new view's address goes into `PROJECT_PAGES` in `tests/support/project_pages.py`, so that the CSP, console, label, name and
axe checks reach it. The browser tests need `scripts/dev scripts/vue.py build` first; `scripts/gates check` runs them
when the interface changed (`aquarium-testing`).

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| UI-06 | Tabler's Sass with its Bootstrap 5.3, only the approved parts, their classes only in components, never their JavaScript |
| UI-07 | Interactive parts from BootstrapVueNext; custom components only where it has none; `notify()` and `confirm()` |
| UI-11 | `ui.json` is the only source of the look, in both schemes, checked at build and start; the modern layer on tokens |
| UI-12 | The design phase ends in tokens; the workbench shows every token and every visible tool, in development only |
| UI-13 | Every program has the status page with jobs, events, system, backup and the last day |
| UI-14 | Accessibility baseline always, WCAG 2.2 AA on request; contrast and focus measured, APCA advises |

All in [rules-look.md](references/rules-look.md). Close by: PLN-16 (design phase, in `aquarium-planning`), STK-02,
STK-04, STK-06 (in `aquarium-stack`), SEC-08 (the CSP, in `aquarium-security`), UI-15 (texts, in
`aquarium-frontend`).

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| Tabler from a CDN, `tabler.min.css` and `tabler.min.js` | Tabler's Sass through `_tabler.scss`, built with the tokens |
| `data-bs-toggle`, Bootstrap's or Tabler's JavaScript | BootstrapVueNext's components |
| BootstrapVue v2: `v-model:visible`, `.sync`, `BAlert show` | BootstrapVueNext (Vue 3): `v-model` on modals, collapses and dropdowns; `BAlert :model-value="true"` (UI-07) |
| `data-bs-theme-primary`, `-font`, `-radius`, Tabler's themes stylesheet | tokens in `ui.json` |
| Tabler Icons (`ti ti-*`, `@tabler/icons`) | `@lucide/vue`; `{% icon %}` on Django pages |
| `text-muted`, `fw-bold`, `w-100`, `bg-blue`, `shadow-sm` on an element | a component, a token in a partial, or nothing |
| `badge bg-success` | `StatusBadge` with a `tone` |
| `me-2` between buttons | `btn-list` |
| `.container-xl` and a `page-header` in a view | the frame and `PageHeader` |
| `<style scoped>`, a color written in a partial | a partial with `var(--…)` from the tokens |
| a spinner, "Loading…" | `SkeletonLines` |
| an alert after saving | `notify()` |
| a font from Google Fonts | a self-hosted font with a free license, named in the tokens (STK-02) |
| a new color for one screen | a token used everywhere it means the same |
| dimmed disabled controls (`opacity`) | the neutral disabled look of the tokens, at least 3:1 (UI-14) |
| animation on every card, entrance effects on load | motion only to answer an action or show a change |
| the design phase as one finished design picked by the agent | directions as equals; the user chooses (PRI-09) |

## 12. Never

- A color, size, font or duration outside `ui.json`.
- A class the stylesheet lacks, a Tabler component class outside its component, a second icon set.
- A library for a purpose the package covers, or one that changes DOM Vue renders (STK-04, STK-05).
- Information by color alone; an icon-only button without a name; a control without a visible focus.
- A visible tool or component without its workbench section.
- A design rule bent silently to match a model.

## 13. Files of this skill

| File | Load when |
| --- | --- |
| [references/rules-look.md](references/rules-look.md) | anything visible: the binding rules |
| [references/guide-screens.md](references/guide-screens.md) | building a view, choosing a layout, writing a partial, a new component, texts on screen |
| [references/guide-design.md](references/guide-design.md) | the design phase, a change of the look, tokens, fonts, contrast |
| `docs/reference/tabler/` (in the project) | before using a part of Tabler: its markup and classes, with how it applies here |
