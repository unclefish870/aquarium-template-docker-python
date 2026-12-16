# Tabler reference

Tabler's documentation of the parts the stylesheet loads (`frontend/src/styles/_tabler.scss`), as Markdown, for
reading without network. Agents read the page of a part here before they use its classes (UI-06).

- Version: `@tabler/core` 1.8.2 (tag `@tabler/core@1.8.2`, commit `b040224aced2f74246ad65f7e0217a9fa22c7a9e`); a structural test checks it against
  `frontend/package.json`.
- Source: https://docs.tabler.io, Tabler's Markdown version of each page as built from that commit; the
  text and examples are Tabler's, unchanged.
- Licence: MIT, Copyright (c) The Tabler Authors (`LICENSE`).
- A part not listed here is not loaded; adding one follows STK-06.

How to read these pages on Aquarium's stack (UI-06, STK-02):

- Icons are Lucide (`@lucide/vue` in the app, `{% icon "name" %}` on Django pages), never Tabler Icons; an example's
  `<svg class="icon">` stands for a Lucide icon.
- Colours are the theme colours from `ui.json`; the named colours are not compiled.
- Utility classes exist for spacing, alignment and the grid only; any other class from an example (`text-secondary`,
  `w-100`, `fw-bold`, …) is not in the stylesheet and does nothing.
- Behaviour comes from Vue and BootstrapVueNext: `data-bs-*` attributes, Tabler's JavaScript and links to a CDN are
  never used.
- Views use the template's components, not the classes they wrap; the note at the top of each page names the one.

| Page | In Aquarium |
| --- | --- |
| [Page layouts](layout/page-layouts.md) | Aquarium has one layout: the vertical sidebar with the header, built by the app's frame (`frontend/src/app/frame/`); Django pages use the centred page. The other layouts are not loaded. |
| [Navbars](layout/navbars.md) | The frame's `AppHeader` and `AppNav` are the navbars; a view never writes one. |
| [Page headers](layout/page-headers.md) | Use `PageHeader` (title, pretitle, actions in its slot `actions`). |
| [Colors](base/colors.md) | Only the theme colours exist (`primary`, `secondary`, `success`, `info`, `warning`, `danger`, `light`, `dark`), from the tokens of `ui.json`; the named colours (`blue`, `azure`, …) are not compiled. |
| [Typography](base/typography.md) | Text sizes and weights come from the tokens; the text utilities shown here are not in the stylesheet. |
| [Prose](base/prose.md) | The class `markdown` sets flowing text: help, licence texts. |
| [Accordion](components/accordion.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Alert](components/alert.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. Feedback after an action is `notify()`, not an alert. |
| [Avatar](components/avatar.md) | Use `InitialsAvatar` and `AvatarStack`: initials on a colour of the palette, no pictures. |
| [Badge](components/badge.md) | Use `StatusBadge` for a state, role or tag; `bg-*-lt` only inside components, and only the theme colours. |
| [Breadcrumb](components/breadcrumb.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Button](components/button.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. Several buttons stand in a `btn-list`. |
| [Card](components/card.md) | `card`, `card-body`, `card-header` and the grid `row-cards`/`row-deck` are open to views; a state edge, a ribbon or a card as a link is `TileCard`, a figure `StatCard`. |
| [Data grid](components/datagrid.md) | Use `KeyValueGrid`. |
| [Divider](components/divider.md) | `hr-text` is open to views, for example "or" between two ways. |
| [Dropdown](components/dropdown.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Empty state](components/empty.md) | Use `EmptyState`, in every list or view without content. |
| [List group](components/list-group.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Modal](components/modal.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. A question before a command is `confirm()`. |
| [Offcanvas](components/offcanvas.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Pagination](components/pagination.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Placeholder](components/placeholder.md) | Use `SkeletonLines` for the loading state of page content. |
| [Popover](components/popover.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Progress bar](components/progress.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Ribbon](components/ribbon.md) | Use `TileCard`. |
| [Status](components/status.md) | Use `StatusDot` and `StatusBadge`; the text says the state, the colour only repeats it. |
| [Step](components/step.md) | Use `StepsBar`. |
| [Switch icon](components/switch-icon.md) | Only the theme switch of the frame uses it. |
| [Tab](components/tab.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Table](components/table.md) | Interactive tables are TanStack Table, plain display a `<table>`; both with `table`, `card-table` and `table-vcenter` inside `table-responsive`. |
| [Tag](components/tag.md) | Chips of a choice are `ComboBox`; a list of tags stands in a `tag-list`. |
| [Timeline](components/timeline.md) | Use `TimelineList`. |
| [Toast](components/toast.md) | Use `notify()`. |
| [Tooltip](components/tooltip.md) | Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript. |
| [Elements](forms/elements.md) | Fields come from BootstrapVueNext's form components inside `useForm` (UI-08); these classes style them. |
| [Fieldset](forms/fieldset.md) | Fields come from BootstrapVueNext's form components inside `useForm` (UI-08); these classes style them. |
| [Helpers](forms/helpers.md) | Fields come from BootstrapVueNext's form components inside `useForm` (UI-08); these classes style them. |
| [Select group](forms/select-group.md) | Fields come from BootstrapVueNext's form components inside `useForm` (UI-08); these classes style them. A choice from many is `ComboBox`. |
| [Validation](forms/validation.md) | Fields come from BootstrapVueNext's form components inside `useForm` (UI-08); these classes style them. Messages come from Zod and the server. |
| [Margins](utilities/margins.md) | Spacing utilities stay in the stylesheet, as do alignment and the grid. |
