# Look and use (UI)

How the interface looks and is used: Tabler's styling through Sass, the components of BootstrapVueNext, the theme from `ui.json`, design tokens and the workbench, the status page and accessibility. Load this file whenever something visible is planned, designed, built or changed.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## UI-06 Styling: Tabler and its Bootstrap 5.3 through Sass

**Rule.**

- The look is Tabler's (`@tabler/core`): only its Sass, with the Bootstrap 5.3 it ships as Sass modules, built by Vite
  into one stylesheet for the Django pages and the Vue app. The package `bootstrap` is not used; Bootstrap's fixes come
  with Tabler's releases.
- **The approved parts** are the lines of `frontend/src/styles/_tabler.scss`: Bootstrap's base, one layout (vertical
  sidebar, header, page header and body, centred page, footer) and the components that the template's components wrap
  (STK-02). Nothing else of Tabler is loaded.
- **Tabler first:** for a new pattern of the interface the agent looks for it in Tabler's parts, the approved ones
  first, before it writes CSS of its own. Another part comes in by its line in `_tabler.scss`, wrapped in a component
  with a workbench section and a test (STK-06); never a second library for the same pattern.
- **Classes stay in components:** in the Vue app, Tabler's component classes (`status-dot`, `empty`, `datagrid`,
  `steps`, `card-status-top`, `bg-*-lt` and the like) appear only inside the component that wraps them (STK-02);
  views use `<StatusBadge>`, `<EmptyState>` and the rest; the islands (UI-03) use the same components. The error and
  maintenance pages have no components and write Tabler's markup themselves. Structure classes are open to every
  view: the grid with `row-cards`
  or `row-deck`, `card` and `card-body`, groups as `btn-list`, `badge-list`, `avatar-list` and `tag-list`, tables
  with `card-table` inside `table-responsive`. Utility classes only for spacing, alignment and the grid; the build
  keeps no others but Tabler's colour classes, which belong to the components, so any other utility does nothing.
- **Only existing classes:** every class comes from Tabler, from Bootstrap as Tabler ships it, or from the project's
  own partials. Class names of own components describe the component, not its look; a component's root class may be
  its name alone (`theme-switch`). Before it uses a part, the agent reads its page in `docs/reference/tabler/`
  (Tabler's documentation for the version in the lock file, with a note on how it applies here) instead of guessing
  classes. A test checks that every class of the Vue components and the Django pages exists in the stylesheet, and
  that Tabler's component classes stand only in their components.
- **Never Bootstrap's or Tabler's JavaScript** (no `data-bs-*` attributes, no classes that only their scripts use);
  behaviour comes from Vue and BootstrapVueNext (UI-07). Never Tabler's icons (Lucide is the icon set), its extra
  stylesheets or its theme attributes and settings (`data-bs-theme-primary` and the like): `ui.json` is the only
  source of the look (UI-11). The build removes Tabler's theme switches from the stylesheet.
- **One prefix:** every custom property that is not a token is named `--bs-…`. Tabler's sources write theirs
  without a prefix; the build adds Bootstrap's, which BootstrapVueNext reads too.
- Dart Sass deprecation warnings are silenced for Tabler's sources only; the project's Sass uses `@use` and builds
  without warnings.
- Own styles live in Sass partials, one per component, using only tokens (UI-11); Vue components have no `<style>`
  block. Plain CSS for layouts that Tabler does not cover: container queries and CSS grid, with tokens.

Typical mistakes from plain Bootstrap, never made: a view with a `.container` of its own instead of the app's frame
and `PageHeader`;
`me-2` between buttons instead of `btn-list`; `bg-*` instead of `bg-*-lt` on badges; own shadows or borders on cards;
colour, size, text or border utilities (`text-muted`, `fw-bold`, `w-100`, `float-end`, `border-top`); a link to a
CDN; Tabler's icon classes (`ti ti-*`).

**Why.** Tabler gives a calm, modern look for program interfaces on top of Bootstrap, whose components and colour
modes are mature and widely known; its parts (cards with figures, states, empty states, timelines) cover what a
program shows. Only its Sass, through the template's components: behaviour stays with Vue, the look with the tokens,
and every program uses the same parts the same way.

**Rejected alternatives.** "Bootstrap alone": a plain look, and every program would build cards, states and empty
states anew. "Tabler with its JavaScript, icons and theme settings": a second behaviour system next to Vue, a second
icon set and a second source of the look. "Bulma, Tailwind or Pico": second styling systems (STK-07). "Tabler's
classes in every view": the look would spread over the markup instead of living in components and tokens.

**Applies when.** Always.

---

## UI-07 Components: BootstrapVueNext

**Rule.** Every interactive element (modal, dropdown, tooltip, popover, toast, offcanvas, tabs, form fields) comes from
BootstrapVueNext. Own components exist only where BootstrapVueNext has none, built on its parts and Tabler's classes:
the app's frame (`frontend/src/app/frame/`) and the components of STK-02, each with its rule of use. A choice from many
is `ComboBox`, a thin wrapper of BootstrapVueNext's `BAutocomplete`. Two functions are used for feedback: `notify()`
shows a toast with an `aria-live` region; `confirm()` shows a dialog that, for a changing or deleting command, first
shows the result of the dry run (UI-18) and then asks. The toast of a change that can be taken back as it was offers
"Undo", which sends the old value with the version the change left (a setting, a preference, holding a schedule or
letting it run again); deleting, and every change `confirm()` asked for, has none, and an error that no view caught
shows its error ID (LOG-05). No other toast, dialog or component library is used.

**Why.** BootstrapVueNext implements Bootstrap's components as real Vue components, with focus handling, positioning
and ARIA done once and tested by many projects. The dry run in `confirm()` shows the user what will happen before it
happens.

**Rejected alternatives.** "Own components for everything": much code for what a maintained library already does
well. "Bootstrap's own JavaScript next to Vue": two owners of the same DOM.

**Applies when.** Always.

---

## UI-11 Theme from `ui.json`

**Rule.** Colours, fonts, spacing, radius, shadow, durations, blur, easing and the values of motion and effects
(lifting, pressing, glass, spacing of patterns) live only in `config/frontend/ui.json`. The build
turns them into Tabler's Sass variables, for what is compiled in, and into custom properties for both colour modes,
which Tabler reads at runtime; Tabler derives its hover, light (`bg-*-lt`) and emphasis shades from them. The text on
a state colour (buttons, `--bs-*-fg`) is always the token `color-accent-text`. The dark scheme is part of `ui.json`
and becomes the dark colour mode, which follows the account's theme (`data-bs-theme` on `<html>`, set by the pages
and the app) and, without a choice, the device's setting; the build makes the packages' own dark rules follow it too.
The program's icon is `config/frontend/icon.svg`, from the
same design. At start the program still checks `ui.json` (names, values, contrast) and refuses to start on an
invalid file. The contrast pairs: text on the background and the surface; every state colour (`color-accent`,
`-muted`, `-ok`, `-info`, `-warning`, `-error`) as text on the background, the surface and its own light shade, and
`color-accent-text` on it, each at least 4.5:1; borders of fields and the focus ring at least 3:1.

**Every visible part takes its colours from tokens; none has a colour mode of its own.** The frame has its own
tokens, in both schemes: the sidebar `color-sidebar-background`, `-text`, `-muted` (its icons and group titles),
`-active` (the view shown, the program's name), `-active-background`, `-border` and `-focus` (its focus ring); the
bar `color-header-background`; headings `color-heading` and `font-heading` (the title of a view keeps the text
colour, as Tabler draws it); `color-icon` colours the icons that take the colour of their text, never those in a
button, a badge, an alert, a status or the sidebar. These tokens are optional: one that `ui.json` leaves out keeps
the sample design (the dark sidebar, the page's surface for the bar, Tabler's heading colour, the text's font, icons
in their text's colour); the sidebar's seven colours come all or none, since a light background of its own with the
dark sidebar's text would be a pair no check sees. The sidebar's colour scheme (its scroll bar) follows its background. Their pairs: the
sidebar's text, muted text and active view on its background, and the active view on the active background, 4.5:1;
its focus ring on both 3:1; headings on the background and the surface 4.5:1; text and muted text on the bar 4.5:1,
controls and the focus ring on it 3:1; icons on the background and the surface 3:1.

The tokens of the template are a sample design, the starting value of every program: the design phase (PLN-16)
replaces them with the program's own, the fonts included (STK-02).

**The modern layer** (`frontend/src/styles/_modern.scss`) is the template's own finish on Tabler's parts, on tokens
only (`ease-spring`, `duration-spring`, `lift`, `press`, `glass-blur`, `glass-opacity`, `dot-gap`, `stack-step`,
`duration-shimmer`): frosted glass for the sticky header and the menu panel of narrow screens, with a solid surface
where the browser has no `backdrop-filter`; a card that leads somewhere lifts with a gradient frame under the pointer;
a pressed button gives way (`scale` of `press`); skeletons shimmer; a dot grid lies behind empty states and the centred
page; toasts stack, newest in front, and fan out under the pointer or the focus. Lifting, pressing and stacking are
CSS on the spring's curve (`ease-spring`). Glass is never so clear that text over it falls below its contrast:
`glass-opacity` is chosen for the worst background, black or white. With reduced motion the layer moves nothing
(UI-14). A program changes the layer only through its tokens. An effect the layer lacks comes in by STK-06: built on
tokens in a partial of the program's own beside it, else the smallest maintained tool; either way with a workbench
section (UI-12).

**Why.** One source for the look (PRI-13). Tabler uses a state colour as text too (light shades, alerts, outline
buttons), so each one is checked as text; the start check catches a broken file before a user sees it. The modern
layer gives every program the same current finish without a second styling system, and its tokens let a design
direction change it without touching its rules.

**Rejected alternatives.** "Hand-written theme CSS": the tokens would have a second source. "Tabler's theme settings
or its themes stylesheet": a second source of the look beside `ui.json` (UI-06). "A text colour token beside each
state colour": more tokens, and Tabler's parts would still write the state colour as text. "A light or dark switch
for the sidebar": too coarse for a design that gives the sidebar a colour of its own, and a part in a colour mode of
its own takes every other colour from that mode, not from the design. "Effects from a package
(Animate.css, AOS, a glass kit) for what the layer covers": a second styling system beside Tabler (STK-01). "Grain from a noise image": a
`data:` address the CSP refuses (SEC-08); the dot grid is drawn with CSS. "A spotlight that follows the pointer":
JavaScript for a decoration.

**Applies when.** Always.

---

## UI-12 Design tokens and the workbench

**Rule.** The design phase (PLN-16) ends with the chosen direction written as design tokens into `ui.json`. The
workbench `/app/styleguide` is the one style guide of the program, a view of the Vue app (UI-05) in development mode
only. It shows every token in light and dark, the contrast pairs with WCAG's ratio and APCA's value (UI-14), the frame
in small (sidebar, bar and headings on their own tokens, light and dark side by side), and one
section for every tool of the package with a visible part (STK-02, STK-03), each with its tool, its building block, its rule of use and a live
example; an example that looks different in the two schemes is drawn twice, light and dark side by side. A table of
contents and a search lead to a section.

- **Development only:** only a build in the dev container has the workbench (the build switch `__WORKBENCH__` in
  `frontend/vite.config.ts`); the image's bundle holds neither the workbench nor its development packages, and outside
  development mode the program answers `/app/styleguide` with 404. Its data, the tokens and the contrast pairs as the
  server checks them, come from `GET /api/v1/workbench`, which answers only in development mode (UI-18).
- **Sections** are registered in `frontend/src/workbench/sections.ts`. The example of a building block lies in the
  block's own folder (`Workbench<Name>.vue`) and its entry between the block's markers, so that pruning the block
  removes both (BLK-03). Each section names the row of the purpose table it shows (`purpose`); a Vitest test checks
  that every row of the interface table has a section, or stands in `WITHOUT_SECTION` as a tool without a visible
  part (a building block not in the program is skipped).
- **Demo data** comes from Faker with a fixed seed per example and a fixed reference date, in the language of the
  interface, so that screenshots stay the same; a language without its Faker locale in
  `frontend/src/workbench/demo.ts` falls back to English, and a program in another language adds its locale there.
  Faker is a development package and never reaches the image.

Playwright checks every section: no CSP violation, keyboard operation, labels and names, contrast; screenshots of the
workbench are part of the interface tests. A new component or tool gets its section in the same step.

**Why.** The workbench makes the design and every shipped tool visible and testable in one place; agents and users
check new components against it. Inside the Vue app it shows the real components with the real stylesheet; built only
into development, it costs the shipped program nothing.

**Rejected alternatives.** "Design documentation as images": it drifts from the real components. "Test the tools only
where the template's pages use them": tools used only by projects would be untested. "A style guide as a Django page
beside the app": a second place that shows the components in another frame than the one they run in. "The workbench
in every build, only locked": Faker and the examples would ship in the image (SEC-13). "Random demo data": every
screenshot would differ.

**Applies when.** Always.

---

## UI-13 Status page in every program

**Rule.** The Vue app has a status page behind the login, showing:

- running jobs with progress and what each uses now (share of a core and memory of its process tree, which the
  executor measures every 5 seconds with `psutil`), the queue, and the interrupted jobs to continue,
- recent events and errors with their error IDs, from the event table (polling, UI-02),
- system status: measured cores and quota, Granian workers and threads, memory, the stage of the memory emergency
  mode, the free space of the volumes and of each external path (DAT-01; one set `read_only` never counts as
  writable),
- the last backup and where it went (BAK), with a warning when that is the disk of `/config`,
- the last 24 hours as charts: memory with the stages of the emergency mode, and jobs and requests, minute
  by minute as the worker process measured them (`GET /api/v1/activity`, a missing minute stays a gap), and the jobs
  that ended per hour by outcome, each bar leading to those jobs.

`status` in a terminal sums up the same day in two lines. The app's pages for jobs (with a job's output through
`logview`, what its process uses now or used on average and at the peak, as `type job` shows it, and with `charts` the
jobs of the last day as bars on the lanes of the slots in use at a time, the emergency stages behind them), schedules
(selection fields that write the cron string, which `timing` reads back the same way for the CLI and the app; the
command line in the one-line code editor, completed from the catalog; with `charts` the runs of the next seven days
from `upcoming` of `dir schedule`) and backups (administrators) belong to the same operation.

The container logs go to stdout and stderr, so that the log views of Unraid, TrueNAS and Portainer show them (LOG-08).

**Why.** Users of NAS containers rarely open a terminal. The status page answers "is it working, and what went wrong?"
where they already are.

**Rejected alternatives.** "Show the log files in the browser": raw logs are hard to read; the event table shows what
matters, with error IDs that point into the logs.

**Applies when.** Always.

---

## UI-14 Accessibility: baseline always, WCAG 2.2 AA on request

**Rule.** The baseline always applies: semantic HTML, full keyboard operation, labelled input fields, visible focus,
sufficient contrast, no information conveyed by colour alone, motion only without `prefers-reduced-motion`; decorative
icons carry `aria-hidden`, a button with only an icon carries `aria-label`; charts have `aria` and `decal` on and show
their data as a table as well. Contrast
is measured, not assumed: Playwright takes every text of the workbench, in light and dark, against the pixels drawn
behind it (tints, glass and every layer below) and checks the WCAG ratio with its own calculation. WCAG exempts
disabled controls; here they take a neutral look of their own from the tokens instead of a dimmed one (full opacity, a
surface in the border colour or none, the muted text) and keep at least 3:1, their texts and the values of disabled
fields measured the same way. The focus is measured by its pixels too: each control of the
workbench drawn with and without its focus, the pixels that change by at least 3:1 cover the area of a 2px line around
it (WCAG 2.2, 2.4.13). `axe-core` checks every page of the app and of the islands, light, dark and on a phone, against
WCAG 2.2 AA and its best practices; contrast is left to the pixel measurement, and a rule is left out only for a page
with its reason in the test. WCAG 2.2 level AA, including a screen reader check, is decided by the user in planning
(`accessibility`). Playwright tests cover keyboard paths, focus and labels: Tab goes through every section of the
workbench, each stop with a visible focus and a name.

- **WCAG decides, APCA advises:** the workbench shows APCA's lightness contrast (Lc, computed with Color.js) beside
  every WCAG ratio, with its level (body text from Lc 75, content text from 60, large text from 45). The ratios of
  UI-11 are the gate; a pair that passes WCAG but stays below the Lc its text needs gets larger or heavier text, never a lower ratio.
- **Reduced motion:** with the device's setting nothing slides, springs, lifts or shimmers; position, size and
  transforms take their end at once and only a fade remains (`MotionConfig` of motion-v follows the setting, the CSS of
  the modern layer and of the components checks the media query, SortableJS gets no animation).
- **What scrolls, the keyboard reaches:** a region that scrolls, such as a wide table on a phone, carries
  `v-scrollable` (`components/scrolling.ts`): while it scrolls it is a stop of the keyboard, a named group; a command
  shown as a block (`pre.command`) wraps instead. A link inside running text is underlined, not set apart by colour
  alone.
- **Every pointer action has a keyboard way:** what is dragged can be moved with the keyboard too. A list put in order
  (block `sortable`) has a handle per entry, a toggle button: Space or Enter picks the entry up, the arrow keys, Home
  and End move it, Space or Enter puts it down, Escape puts it back; every step is announced in a live region.

**Why.** The baseline costs little when built in from the start. Measuring the drawn colours checks what the user
really sees, however Bootstrap derives its shades. APCA judges thin and small text more truthfully than WCAG 2, but it
is a draft; as advice beside the WCAG gate it improves weak pairs without moving the bar.

**Rejected alternatives.** "Accessibility later": retrofitting it means reworking every component. "Check only the
token pairs": derived shades and glass surfaces would go unchecked. "AA for everyone": a significant effort that not
every private tool needs. "APCA as the gate": a draft standard would decide what passes, and WCAG 2 ratios that users
and audits expect would no longer be guaranteed. "Drag and drop without a keyboard way": the order could not be
changed without a pointer. "Bootstrap's dimmed disabled controls": the text of a disabled primary button kept 1.3:1
and was barely readable.

**Applies when.** Always.
