# Guide: building screens

How the screens of an Aquarium program are put together from the package's parts. This guide is not a rule set: the
UI rules decide, the guide shows how. The template's views are the reference (ARC-08); the workbench shows every part
live in both schemes (`/app/styleguide` in the dev container).

## 1. Patterns for the common views

Program interfaces repeat a few kinds of view. Start from the matching one; the template has an example of each.

| Kind | Built as | Example in the template |
| --- | --- | --- |
| **List** of records | `PageHeader` with export and "new" as actions; filters in a `form` row above; the list in a card (table or cards); `EmptyState`; "more" below | `JobsView`, `SchedulesView` |
| **Detail** of one record | `PageHeader` with the record's name and its actions; facts in `KeyValueGrid`; what happened in `TimelineList`; output in `LogView` | `JobView` |
| **Form** to make or change | a card with the fields in the grid, `FormProblems` on top, the buttons at the end in a `btn-list` (primary first) | `ScheduleForm`, `AccountView` |
| **Overview** with figures | `row row-deck row-cards` of `StatCard`s (with sparklines), then the charts, then what needs attention as `TileCard` or a short list | `StatusView` |
| **Settings** | groups as cards, one `SettingField` per value, where each value comes from, a restart hint | `SettingsView` |
| **A process in steps** | `StepsBar` on top, one step's form at a time, "back" and "next" | the setup island (`SetupIsland.vue`) |
| **Administration** | tiles (`TileCard` as link) to the views below `/admin/`, each leading back | `AdminView` |

**Order on a page:** what the user came for first, actions where the eye ends (the head's right side for the whole
view, a card's footer for that card), dangerous actions apart and in `outline-danger`, never the first button.

**Density.** Program interfaces are tools used again and again: compact tables (`table-vcenter`), the base font size
of the tokens, no hero areas, no marketing sections. White space separates groups, it does not decorate.

**One primary button per area.** The main action of a view or form is `variant="primary"`; the others
`outline-secondary` or `link`. Two primaries side by side make the user think.

**Width.** Long text and forms keep a readable width (the tokens `width-content`, `width-field`); lists and tables
take the whole width.

## 2. Responsive behavior

- The frame does the navigation: on a narrow screen the sidebar becomes the side panel behind the menu button. A view
  adds nothing of its own for that.
- The grid's columns stack below their breakpoint: give every column its full width first (`col-12`) and the
  narrower ones from a breakpoint (`col-md-6`, `col-xl-4`).
- A table wider than the screen scrolls inside `table-responsive` with `v-scrollable`, so the keyboard reaches it; its
  first column says what the row is.
- Buttons in a `btn-list` wrap by themselves; a toolbar with many actions keeps two or three and puts the rest in a
  `BDropdown`.
- A card that must adapt to its own width (a tile on the dashboard, a card in a pane) uses a container query in its
  partial, not a breakpoint of the window.
- Check every view at 390 × 844 (the phone of the browser tests) and at 1280 wide, in both schemes.

## 3. Custom styles

**When.** Only when the parts and the kept utilities cannot say it: a layout of its own (a calendar grid, a board),
the size of a measured area, a detail of a custom component. Not for color, size or shadow on existing parts.

**How a partial looks:**

```scss
// The total of an invoice (F-INVOICE-01): the amount large, its currency small beside it, on the card's surface.
.invoice-total {
  display: flex;
  align-items: baseline;
  gap: calc(var(--space) / 2);
  font-variant-numeric: tabular-nums;
}

.invoice-total-currency {
  color: var(--color-muted);
}

@container (width < 20rem) {
  .invoice-total {
    flex-direction: column;
  }
}
```

- A comment at the top says what the partial styles and for which function.
- Values come from the tokens' custom properties, named as in `ui.json` (`var(--space)`, `var(--color-muted)`,
  `var(--radius)`, `var(--duration)`), or from the token module (`@use "aquarium:tokens" as t;`) where Sass needs a
  value at build, as `_frame.scss` does. Never a hex color, a pixel size, a shadow or a
  duration written out.
- Class names: the component's name, then the part (`invoice-total`, `invoice-total-currency`); a component's root
  class may be its name alone. A name says what the thing is, never how it looks.
- `@use`, never `@import`; no Sass warnings; stylelint orders the properties.
- Motion in a partial checks `@media (prefers-reduced-motion: reduce)` and then moves nothing.

**Where it goes.**

| Component | Partial | Loaded |
| --- | --- | --- |
| a base component in `src/components/` or the frame | `src/styles/_<name>.scss` | `@use "<name>";` in `src/styles/site.scss`, before `modern` |
| a module's or a block's component | `src/<folder>/<folder>.scss` | `import "./<folder>.scss";` in the component that needs it; its path in the list of stylesheets in `tests/build/classes.test.ts` (a block's line between its markers) |

The class test builds every listed stylesheet; a partial missing from the list makes the classes of its components
look unknown, and the test says so.

## 4. A component of its own

Build one only after §3 of the skill found nothing. Then:

- **Name and place:** `PascalCase.vue`; in `src/components/` when several modules use it, in the module's folder
  otherwise. A comment at the top: what it shows, which part of Tabler it wraps, its rule of use.
- **Props in the template's words:** `tone: Tone` for a theme color, `label` for the words that carry the meaning,
  `title`/`subtitle`, `icon: Component` for a Lucide icon, `size` with a union of the sizes the part has, a boolean
  per variant (`simple`, `horizontal`, `dot`, `pulse`). The text always says what the color says.
- **Slots** for content the caller shapes (`actions`, `chart`, `value`), each rendered with its wrapper only when
  filled.
- **Accessibility built in:** the right element (`button`, `a`, `ul`, `dl`, `time`), names for icon-only controls,
  `aria-hidden` on decoration, a live region where it announces something, keyboard ways for every pointer action.
- **Its part's classes** belong to it alone: add their pattern and the component to `WRAPPED` in
  `tests/build/classes.test.ts`.
- **Its workbench section** in the same step: an example with demo data from `demo(language, seed)`, drawn in both
  schemes when it looks different in them, registered in `src/workbench/sections.ts` with `purpose` (its row of
  STK-02), `group`, `tool`, `schemes`; texts `vue.workbench.section.<id>.title` and `.rule` (the rule of use in one
  sentence).
- **Tests:** Vitest for what it renders and emits; the browser tests then measure its contrast, focus and names in the
  workbench, and its screenshot is written once (`--update-screenshots`), looked at, and committed.

## 5. Words on screen

| Place | Write | Not |
| --- | --- | --- |
| button | the action and its object: "Delete schedule", "Run now" | "OK", "Submit", "Yes" |
| message after it | the same verb, done: "Schedule deleted" | "Success!" |
| confirmation | what will happen and what cannot be undone, with the dry run's lines | "Are you sure?" |
| error | what went wrong and what to do: "The file is larger than 10 MB. Choose a smaller one." | "Oops", "Something went wrong", an apology |
| empty state | what is missing and how it comes: "No schedules yet" with "New schedule" | "No data" |
| label | the thing in the user's words: "Runs every" | the field's code name |
| help below a field | what is allowed, with an example | a repeat of the label |

Sentence case everywhere, no capitals for labels, no exclamation marks, no filler. One name for one thing through
the whole program, the same in the CLI's messages (shared text keys). The people who sign in are *users*. Aquarium's
own parts keep their names (Steward, Watcher, Scribe …) in every language.

## 6. Icons

- Lucide only, imported one by one (`import { CalendarClock } from "@lucide/vue"`), with the class `icon`.
- Beside text an icon is decoration (`aria-hidden="true"`); alone in a button the button gets `aria-label`.
- One icon for one meaning across the program; the sidebar's icons name the views.
- On Django pages `{% icon "name" %}` takes it from `icons.svg`; the build collects the names the templates use.
- A model's icon that Lucide lacks becomes the most similar Lucide icon, told and recorded (PLN-16).

## 7. Motion

Motion answers an action or shows a change; it never decorates a page load.

| Wanted | Tool |
| --- | --- |
| an element comes, goes, changes color or opacity | Vue `<Transition>` with CSS on the tokens' durations |
| items of a list come, go or move | AutoAnimate |
| something springs, is pulled and snaps back, or leaves moving | motion-v through `src/components/motion.ts` |
| a figure counts to its new value | Number-Flow (`StatCard`, `RollingText`) |
| one view to the next, two states of a view | View Transitions (`src/app/transitions.ts`) |
| a card lifts, a button gives way, toasts stack | the modern layer, already on every such part |

With reduced motion nothing slides, springs, lifts or shimmers; only a fade remains, and the browser tests check it.

## 8. Before calling a screen done

- [ ] Starts with `PageHeader`; parts from the table of the skill; no class the stylesheet lacks.
- [ ] Loading, empty, failed and filled states seen.
- [ ] Light, dark, 390 px and 1280 px looked at.
- [ ] Tab reaches every control in order, each with a visible focus and a name; nothing needs a pointer only.
- [ ] Color never carries meaning alone; texts from i18n in every UI language.
- [ ] A new component has its section, its test and its looked-at screenshot; a new view its address in
      `PROJECT_PAGES`.
- [ ] `scripts/dev scripts/vue.py check` and the related Vitest tests green; the browser tests at the step's gate.
