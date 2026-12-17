<!-- Tabler documentation, @tabler/core@1.8.2 (commit b040224aced2), https://docs.tabler.io/ui/components/ribbon.md as built from that commit. MIT license, see LICENSE in this folder. Copied unchanged; replaced as a whole with the next version. -->

> **In Aquarium:** Use `TileCard`.

# Ribbon

> A ribbon is a small label pinned to the edge of a card, for a status such as new or featured.

Highlight cards and other elements with ribbons. Change the position, color, and shape, or add icons and text.

Source: https://docs.tabler.io/ui/components/ribbon

---

## Default markup

Put a `.ribbon` element inside a card. It can hold an icon or a short text.

```html
<div class="card">
  <div class="card-body" style="height: 5rem"></div>
  <div class="ribbon">
    <!-- Download SVG icon from http://tabler.io/icons/icon/star -->
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" class="icon">
      <path d="M12 17.75l-6.172 3.245l1.179 -6.873l-5 -4.867l6.9 -1l3.086 -6.253l3.086 6.253l6.9 1l-5 4.867l1.179 6.873l-6.158 -3.245" />
    </svg>
  </div>
</div>
```

## Ribbon position

By default, a ribbon sits on the end edge of its parent (the right edge in left-to-right layouts), near the top. You can change the position by adding one of the following classes to the element:

- `ribbon-top` - moves it to the top edge, near the end
- `ribbon-bottom` - moves it to the bottom of the end edge
- `ribbon-start` - moves it to the start edge (the left edge in left-to-right layouts)

You can combine `ribbon-start` with `ribbon-top` or `ribbon-bottom` for more positions. For example, `.ribbon.ribbon-top.ribbon-start` puts the ribbon on the top edge, near the start.

```html
<div class="card">
  <div class="card-body" style="height: 5rem"></div>
  <div class="ribbon ribbon-top ribbon-start">
    <!-- Download SVG icon from http://tabler.io/icons/icon/star -->
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" class="icon">
      <path d="M12 17.75l-6.172 3.245l1.179 -6.873l-5 -4.867l6.9 -1l3.086 -6.253l3.086 6.253l6.9 1l-5 4.867l1.179 6.873l-6.158 -3.245" />
    </svg>
  </div>
</div>
```

## Ribbon color

Set the ribbon color with a `bg-*` class from the [color palette](/ui/base/colors).

```html
<div class="card">
  <div class="card-body" style="height: 5rem"></div>
  <div class="ribbon bg-red">
    <!-- Download SVG icon from http://tabler.io/icons/icon/star -->
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" class="icon">
      <path d="M12 17.75l-6.172 3.245l1.179 -6.873l-5 -4.867l6.9 -1l3.086 -6.253l3.086 6.253l6.9 1l-5 4.867l1.179 6.873l-6.158 -3.245" />
    </svg>
  </div>
</div>
```

## Ribbon text

A ribbon can hold a short text, such as NEW or SALE.

```html
<div class="card">
  <div class="card-body" style="height: 5rem"></div>
  <div class="ribbon bg-green">NEW</div>
</div>
```

## Bookmark ribbon

Add `.ribbon-bookmark` to give the ribbon a bookmark shape.

```html
<div class="card w-100">
  <div class="card-body" style="height: 5rem"></div>
  <div class="ribbon ribbon-bookmark bg-orange">
    <!-- Download SVG icon from http://tabler.io/icons/icon/star -->
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" class="icon">
      <path d="M12 17.75l-6.172 3.245l1.179 -6.873l-5 -4.867l6.9 -1l3.086 -6.253l3.086 6.253l6.9 1l-5 4.867l1.179 6.873l-6.158 -3.245" />
    </svg>
  </div>
</div>
```

## Accessibility

- A ribbon is a short label placed over a card. Keep the text in the markup rather than in a background image, or it is lost to a screen reader.
- A screen reader reads the ribbon where it is in the markup, not where it appears on screen. Put it near the card title so it is announced with it.
- An icon-only ribbon needs an `aria-label`, or a `visually-hidden` word next to the icon.
- The ribbon sits on top of the card, so check the contrast against whatever is behind it - a photo needs an overlay.
