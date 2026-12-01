# Debugging the interface: Vue, Vitest, the browser

How to find a bug that shows in the Vue app or only in a real browser. The Python side is
[guide-loops.md](guide-loops.md); how the app is written is `aquarium-frontend`, how its tests are written
`aquarium-testing` guide-interface-tests.

## 1. Server or interface

First decide which side is wrong; it halves the search.

1. **The answer of the API call** that fills the view: the call alone through the `web` fixture
   ([guide-loops.md](guide-loops.md) §1), or in the user's browser the network tab. A wrong answer is a server bug.
2. **A right answer, a wrong screen** is an interface bug: a Vitest test of the view with that answer from an MSW
   handler is the loop (§3).
3. **An error no view caught** reaches the server's log as `browser_error` with `kind` (`vue`, `error`,
   `rejection`), the message, `stack`, `page` and the error ID the app showed; `type error <ID>` finds it. The built
   files have no source maps and short names, so the stack names a built file: find the code by the message and the
   page, then reproduce it with the dev server (`scripts/dev scripts/vue.py dev`, `http://localhost:5173/`), where Vite
   serves the sources, or in a Vitest test.
4. **Only in the built app** (the CSP, hashed files, the service worker, the pages outside the app, the islands):
   a browser test is the loop (§4).

## 2. Vue symptoms and their usual causes

The common pitfalls are in `aquarium-frontend` guide-web-app §7; this table starts from what is seen.

| What is seen | Usual cause | Check |
| --- | --- | --- |
| the screen does not follow a change | reactivity lost: a `reactive` or a store destructured, a plain variable instead of a `ref`, a ref inside an array, a `Map` or a `Set` read without `.value` | the value through `storeToRefs`, `toRefs` or `state.x` |
| `[object Object]` or a ref shown as an object | only refs at the top of the script are unwrapped in the template; a ref inside an object is not | destructure it to the top, or `.value` |
| a `computed` stops updating | it read a non-reactive value (a plain variable, `Date.now()`, the browser's storage) and returned before its reactive ones | every input reactive, or read before the branch |
| a watcher never fires | `watch(state.count, …)` watched the number, not the property | `watch(() => state.count, …)` |
| a `watchEffect` misses changes | only what it reads before its first `await` is tracked | read the values first, or `watch` with explicit sources |
| a watcher reads the old DOM | it runs before the DOM is updated | `flush: "post"`, or `await nextTick()` |
| a deep watcher's old and new values are the same | the object was changed in place; both point to it | copy what must be compared |
| an older answer overwrites a newer one | a watcher's request returned after a later one | the query key does it; else cancel in `onCleanup` |
| a lifecycle hook, a watcher or `provide` does nothing | registered after an `await` in `setup` or in a callback | register synchronously, do the async work inside |
| `inject` gives `undefined` or the default | no ancestor provides it, or it was provided after an `await`; a plugin installed after `mount` | the provider in the tree, synchronous; the plugin before `mount` |
| an injected value does not follow | `.value` was provided, not the ref | provide the `ref` or a `computed` |
| the parent's ref to a child has nothing | `<script setup>` exposes nothing | `defineExpose` in the child, before any `await` |
| `@click` on a component does nothing | the component neither emits `click` nor passes attributes to a clickable root | emit it, or put the listener on the element inside |
| an event arrives twice | the component emits an event with a native name it did not declare in `defineEmits`, so the native one falls through too | declare it |
| list rows swap their state, a field keeps the wrong text | `v-for` without a stable key, or the index as key | the record's ID as `:key` |
| a template ref is `null` | read before mount or after `v-if` removed the element | `useTemplateRef`, checked; read in `onMounted` or after `nextTick()` |
| "Cannot read properties of undefined" in a template | the data is not there yet (a query's data is `undefined` until its first answer), or `v-if` comes after the access | render by the query's state (`aquarium-frontend` guide-web-app §2) |
| a `v-model` field starts empty | the initial value is in a `value` attribute, which `v-model` ignores | the value in the model |
| a number field gives `""` | an empty number input is an empty string, also with `.number` | handle the empty case in the form's schema |
| the parent and the child disagree on a model | `defineModel` with a default the parent never received | the default in the parent's state |
| a change inside a model object does not reach the parent | a property was changed, the model was not set | set a new object |
| a transition does not play | the same element was reused | a `key` that changes |
| after an update, an open tab fails to load a view ("Failed to fetch dynamically imported module") | the tab still holds the old build's file names, which the new image no longer has | a reload; not a code bug |

**When the cause is not visible:** Vue's debug hooks name the dependency that tracked or triggered: `onTrack` and
`onTrigger` in the options of `computed`, `watch` and `watchEffect`, `onRenderTracked` and `onRenderTriggered` in a
component. They work only in development builds (the dev server, Vitest), never in the built app. Each line with the
tag (SKILL §4), removed before the commit.

## 3. Vitest as the loop

- `scripts/dev scripts/vue.py related <file>` runs the tests that import a file; never Vitest from the project root.
- The loop for a view: mount it with the answer that shows the bug from an MSW handler, act as the user (`trigger`,
  `setValue`, each awaited, then `flushPromises()`), assert the wrong text or state. The patterns:
  `aquarium-testing` guide-interface-tests §2–§4.
- **A warning or an error on the console fails the test** (`frontend/tests/setup.ts`). A Vue warning that suddenly
  fails a test is a finding, often the cause itself ("Extraneous non-emits event listeners", "injection not found",
  "Invalid prop"). A test that expects a message replaces the console function itself and checks what it got.
- **Red only together:** a module that keeps something across tests (a cache loaded once, fake timers left on, a
  handler not reset). `vi.useRealTimers()`, `vi.restoreAllMocks()`, `vi.resetModules()`; MSW handlers are reset after
  every test.
- **Timing:** never a fixed number of `flushPromises()` for something that appears later; wait for the element
  (`shown(selector, text)`).

## 4. A red browser test

1. **Alone:** `scripts/dev pytest -n 0 tests/browser/<file>::<test>`. The browser tests start `serve` and build the
   interface first, so the first run takes a while; later runs in the same session are faster.
2. **Read the failure:** Playwright names the locator and what it found instead (none, several, hidden, another
   text). The `page` fixture fails the test with every console error, which includes every violation of the CSP: the
   message names the blocked source or the script.
3. **Look:** `page.screenshot(path=".git/debug/<name>.png")` at the point of doubt, then read the image; or a trace
   (§5), which holds every step with its DOM, network and console.
4. **Flaky:** a wait for a time (`wait_for_timeout`) instead of `expect(locator)`, which waits by itself; an animation
   or a transition still running; a request still open when the test reads. Wait for the state the user would see.

## 5. A Playwright trace

A trace records every action of a test with a DOM snapshot before and after, the network, the console and the
errors, and the command line reads it without a window. The tests do not record one by default; for the search, add
it to the one test and remove it again:

```python
def test_the_invoice_shows_its_total(page: Page) -> None:
    page.context.tracing.start(screenshots=True, snapshots=True)  # DEBUG-a4f2
    try:
        ...  # the test as it was
    finally:
        page.context.tracing.stop(path=".git/debug/trace.zip")  # DEBUG-a4f2
```

Create `.git/debug/` first (`mkdir -p .git/debug`). Then read it. `trace open` extracts into `.playwright-cli/` below the current folder, so work inside `.git/debug/`:

```bash
scripts/dev bash -c 'cd .git/debug && playwright trace open trace.zip'          # browser, duration, counts
scripts/dev bash -c 'cd .git/debug && playwright trace actions --errors-only'   # the failed actions with their IDs
scripts/dev bash -c 'cd .git/debug && playwright trace action 12'               # parameters, log, source line, snapshots
scripts/dev bash -c 'cd .git/debug && playwright trace snapshot 12 --phase before'   # the page's accessibility tree then
scripts/dev bash -c 'cd .git/debug && playwright trace requests --failed'       # answers with a status of 400 or more
scripts/dev bash -c 'cd .git/debug && playwright trace console --errors-only'   # console errors, CSP violations included
scripts/dev bash -c 'cd .git/debug && playwright trace errors'                  # errors with their stacks and actions
```

More: `trace actions --grep "click"`, `trace request <id>` (headers and body), `trace screenshot <id>`,
`trace snapshot <id> -- eval "document.querySelector('.alert').textContent"`, `trace attachments`. The order of a
typical search: the failed action, what the page looked like just before it, a failed request, a console error.
A trace holds the cookies and the bodies of every request: it stays in `.git/debug/`, is never pasted whole and never
committed. At the end `playwright trace close` (inside `.git/debug/` as well), the two lines out of the test,
`.git/debug/` deleted.

## 6. The user's browser

When only the user's browser shows it (their data, their device, an extension, a proxy in front of the program):
ask for numbered steps they took, the address, the time, the error ID the frame showed, a screenshot, and the
messages of the browser's console. The error ID leads to `browser_error` in the log (§1). Then build the loop with
their data, anonymised, in a Vitest or browser test.
