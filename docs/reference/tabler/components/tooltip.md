<!-- Tabler documentation, @tabler/core@1.8.4 (commit 4ef3bd996d75), https://docs.tabler.io/ui/components/tooltip.md as built from that commit. MIT license, see LICENSE in this folder. Copied unchanged; replaced as a whole with the next version. -->

> **In Aquarium:** Use BootstrapVueNext's component, which writes these classes; never `data-bs-*` or Tabler's JavaScript.

# Tooltip

> A tooltip is a short text label that appears when the user hovers over or focuses an element. It explains a control that isn't clear on its own.

Explain interface elements with tooltips shown on hover. Control placement and add HTML content.

Source: https://docs.tabler.io/ui/components/tooltip

---

## Default markup

Add `data-bs-toggle="tooltip"` and a `title` to the element. `data-bs-placement` puts the tooltip at the top, bottom, left or right.

```html
<div class="btn-list">
  <button type="button" class="btn" data-bs-toggle="tooltip" data-bs-placement="top" title="Tooltip on top">Tooltip on top</button>
  <button type="button" class="btn" data-bs-toggle="tooltip" data-bs-placement="right" title="Tooltip on right">Tooltip on right</button>
  <button type="button" class="btn" data-bs-toggle="tooltip" data-bs-placement="bottom" title="Tooltip on bottom">Tooltip on bottom</button>
  <button type="button" class="btn" data-bs-toggle="tooltip" data-bs-placement="left" title="Tooltip on left">Tooltip on left</button>
</div>
```

## Tooltip with HTML

Set `data-bs-html="true"` to allow HTML in the title, for example to emphasize one word.

```html
<button type="button" class="btn" data-bs-toggle="tooltip" data-bs-html="true" title="<em>Tooltip</em> <u>with</u> <b>HTML</b>">Tooltip with HTML</button>
```

## Options in one attribute

Set several options together as JSON in `data-bs-config`. A separate `data-bs-*` attribute, such as `data-bs-placement`, wins over the same key in it.

```html
<button type="button" class="btn" data-bs-toggle="tooltip" data-bs-config="{&quot;placement&quot;: &quot;bottom&quot;, &quot;delay&quot;: 300}" title="Tooltip set with data-bs-config">Tooltip with config</button>
```

## JavaScript

Tabler automatically initializes all elements with `data-bs-toggle="tooltip"` on page load. This is the code that runs:

```ts
// `data-bs-delay` on the element, or `delay` in `data-bs-config`, wins over the shorter default delay.
registerPlugin(Tooltip, {
  selector: '[data-bs-toggle="tooltip"], [data-tblr-toggle="tooltip"]',
  when: 'ready',
  config: (element) => ({
    delay: dataOption(element, 'delay') ?? { show: 50, hide: 50 },
    placement: dataOption(element, 'placement') ?? 'auto',
  }),
})
```

_Source: `core/js/src/tooltip.ts`_

To use your own options, create the instance yourself. It replaces the one Tabler created, so only your options apply:

```js
const el = document.getElementById('my-tooltip');
new tabler.Tooltip(el, { customClass: 'tooltip-wide', delay: 300 });
```

To read or control the existing instance without changing its options, use `tabler.Tooltip.getInstance(el)` or `tabler.Tooltip.getOrCreateInstance(el)`.

### Promise return values

`show()`, `hide()` and `toggle()` return a Promise that resolves after the transition ends, right after `shown.bs.tooltip` or `hidden.bs.tooltip` fires. Use it to run code after the tooltip has finished opening or closing:

```js
const tooltip = tabler.Tooltip.getOrCreateInstance(el);
await tooltip.show();
console.log('Tooltip is visible');
```

The Promise never rejects. It also resolves, without doing anything, when the call has no effect. `show()` does nothing when the tooltip has no content, is disabled, or a listener called `preventDefault()` on `show.bs.tooltip`. On a tooltip that is already shown it rebuilds the tip. `hide()` does nothing when the tooltip is already hidden or `hide.bs.tooltip` was prevented. `toggle()` does nothing when the tooltip is disabled.

Otherwise it waits for the `delay` option first. A call in the other direction during that wait, when the pointer leaves or focus moves, replaces the pending one, and the earlier Promise resolves without the tooltip being shown or hidden. A repeated `toggle()` while the tooltip waits to open resolves at once and leaves the pending one running. While the tooltip waits to close, a repeated `toggle()` restarts the delay. The earlier Promise resolves at once and the new one waits until the tooltip is hidden.

So `await tooltip.toggle()` doesn't guarantee that the tooltip is visible. To act only when the tooltip has changed state, listen for `shown.bs.tooltip` or `hidden.bs.tooltip` instead.

## Accessibility

- A tooltip only describes. It never replaces a name. The trigger still needs its own text or `aria-label`.
- The trigger must be focusable. Bootstrap shows the tooltip on focus as well as on hover, so a `span` or an `a` without `href` leaves keyboard users with nothing.
- Never put a link, a button or a form field inside a tooltip. It disappears on blur, so nothing in it can be reached. Use a popover for that.
- Tabler enables HTML in a tooltip only when you set `data-bs-html="true"`. Leave it off for text that comes from users.
- Don't attach a tooltip to a disabled control. A disabled element fires no events. Wrap it in a focusable span instead.
