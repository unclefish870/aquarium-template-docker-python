# Testing the interface: Vitest and the browser

Guidance, not binding: how the Vue app, its composables and its pages are tested in an Aquarium program. Two kinds of
test, each for what the other cannot see:

| Vitest (`frontend/tests/`) | Browser (`tests/browser/`) |
| --- | --- |
| jsdom in Node, the API answered by MSW | the built interface on a running `serve`, Chromium through Playwright for Python |
| logic, states, texts, forms, what a view shows for an answer | the journey a user takes, the real server, CSP, layout, contrast, focus, phone width |
| milliseconds per test, every changed file in `check` | seconds per test, `heavy`, after a change of the web side |

A rule of thumb: everything a view does with an answer of the API is a Vitest test; that the view and the server work
together, and how it looks and is used, is a browser test. The browser checks of every view (CSP, console, names, axe
in light and dark and on a phone) run by themselves once the view's address is in `PROJECT_PAGES`
(`tests/support/project_pages.py`).

## 1. What Vitest gives every test

`frontend/tests/setup.ts` runs before every test file:

- **MSW** answers the API with the handlers of `tests/server.ts`, typed from the generated client and filled with the
  real English texts. A call nobody answers fails the test; a test changes one answer with `server.use(...)`, and the
  handlers go back after it.
- **The console:** a warning or an error from Vue, the router or jsdom fails the test that caused it. A test that
  expects one replaces the function itself (`vi.spyOn(console, "warn")`) and checks what it got.
- **Calls a test started** belong to it: before the next test, the setup waits until none is under way. A test that
  holds an answer back gives it before it ends.

`tests/app/mount.ts` mounts as `main.ts` does: `mountApp(path)` the whole app at an address below `/app/`, with
Pinia, Pinia Colada, BootstrapVueNext and the router in memory; `mountPart(component, props)` one component with the
texts; `shown(selector, text)` waits for an element that appears late (modals, toasts, the side panel); `enabled()`
for a button once it can be pressed; `typeInto()` for a field outside the wrapper; `unmountAll()` ends everything a
test mounted, since a mounted app keeps polling.

## 2. A function or a composable

Pure logic (formatting, permissions, derived states, a cron string) is tested by calling it; that is why it lives in
plain functions (`aquarium-frontend`):

```ts
describe("an invoice's amount", () => {
  it("M2-S1-AC3 shows cents as euros with two decimals", () => {
    expect(amountText(150050, "de")).toBe("1.500,50 €");
    expect(amountText(5, "en")).toBe("€0.05");
  });
});
```

A composable that only uses reactivity runs inside an `effectScope`; one that needs a component's life (mount,
unmount, inject) gets a small host component through `mountPart`. Time is fake where the composable waits:

```ts
beforeEach(() => vi.useFakeTimers({ now: 0 }));
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("asks again after a second while the invoice is being sent", async () => {
  const scope = effectScope();
  const asked = vi.fn(async () => {});
  scope.run(() => useSending({ refetch: asked }));
  await vi.advanceTimersByTimeAsync(3_000);
  scope.stop();
  expect(asked).toHaveBeenCalledTimes(3);
});
```

The template's own example is `frontend/tests/app/polling.test.ts`.

A function that reads or formats text it did not write itself (placeholders, a tool's colors, a stored layout) has a
`fast-check` property in Aquarium Core, and in the project's own code when the user chose property-based tests
(QUA-12): `await fc.assert(fc.property(fc.string(), (text) => ...))` in an `async` test, as in
`frontend/tests/texts.test.ts`. Up to fast-check 4, `fc.assert` was synchronous and `fc` the default import; since 5 it
returns a promise, without `await` the test ends before its examples ran, and the import is
`import * as fc from "fast-check"`.

## 3. A view

```ts
afterEach(() => unmountAll());

it("M2-S2-AC1 lists the invoices newest first", async () => {
  server.use(
    http.get("/api/v1/dir/invoice", () =>
      HttpResponse.json({ schema_version: 1, invoices: [INVOICE_2, INVOICE_1], next: null }),
    ),
  );
  const { wrapper } = await mountApp("/invoices");
  expect(wrapper.findAll("tbody tr").map((row) => row.find("td").text())).toEqual(["2026-002", "2026-001"]);
});

it("says so when there is no invoice yet", async () => {
  server.use(http.get("/api/v1/dir/invoice", () => HttpResponse.json({ schema_version: 1, invoices: [], next: null })));
  const { wrapper } = await mountApp("/invoices");
  expect(wrapper.text()).toContain("No invoices yet");
});
```

For every view: the four states (loading, empty, error, data), each action with its answer, the refusal of a role
(`server.use(answers.session(MEMBER))`), a changed record (412) and an error of the server shown in its words. The
answers are typed from `src/api/generated.ts`; a field the API does not have fails `vue-tsc`.

**Interactions** are awaited: `await button.trigger("click")`, `await input.setValue("x")`. After an action that
calls the API, `await flushPromises()`; what appears after animation frames (a modal, a toast) is found with
`await shown(".modal", "Delete invoice 2026-001?")`. **What the test sent** is checked in the handler: record the
request's body in the test and assert on it after the action, rather than counting calls.

**Finding elements:** by role, label or text, as a user would (`wrapper.get("button[aria-label='Delete']")`,
`findAll("tbody tr")`); a class of our own components is fine where it names what the element is. No `data-testid`
added for a test.

## 4. Pitfalls in Vitest

| Pitfall | Do |
| --- | --- |
| an assertion right after `trigger` without `await` | await every `trigger` and `setValue`, then `flushPromises()` for calls |
| a fixed number of `flushPromises()` for a modal | `shown(selector, text)`, which waits until the element stays |
| fake timers left on | `vi.useRealTimers()` and `vi.restoreAllMocks()` in `afterEach` |
| a module that loads something once (`checker ??= load()`) keeps it across tests | `vi.resetModules()` and import it again in the test |
| `vi.mock` of the client or of `api/http.ts` | an MSW handler; the real client, the real keys |
| a snapshot of a whole view | assertions on the rows, texts and states the criterion names |
| Vitest run from the project root | `scripts/dev scripts/vue.py related <file>`; from the root it writes `node_modules/` there |

## 5. A browser test

A journey through the project's own view is a browser test when the user chose browser tests at setup (QUA-14) or an
acceptance criterion can only be proved in a real browser; otherwise its Vitest tests and the browser checks of
every page prove it. With browser tests chosen, each main task of `docs/functional-spec.md` gets one journey through
the real server from the first screen to the end the user sees, with a partial success (some items fail) and the
page saying what comes next. Green component tests do not show that a person who does not know the technical names
finds the way. The browser tests are pytest with Playwright's synchronous API. `tests/support/browsing.py` builds the interface
once per run, starts `serve` with Granian and its worker on a free port, sets up the first account `admin` and hands
out:

| Fixture or helper | Gives |
| --- | --- |
| `page` | a signed-in page; any console error, a CSP violation included, fails the test |
| `visitor` | a page that is not signed in |
| `server` | the running program: `server.base`, `server.config` |
| `watched(browser, server, expected, **options)` | a page in a context of its own (another viewport, color scheme, a second account): `pages = watched(...)`, `page = next(pages)`, and `next(pages, None)` at the end checks its console; `expected` lets through the console errors the test provokes |
| `run(server, "dir", "invoice")` | a command line in the running program, to prepare or check data |
| `accessibility_violations(page)` | axe on the page as it is now |
| `screenshots` | the visual comparison against `tests/browser/screenshots/<architecture>/` |

```python
pytestmark = pytest.mark.heavy  # its own serve and browser


@pytest.mark.ac("M2-S4-AC1")
def test_an_invoice_is_created_and_shown_in_the_list(page: Page) -> None:
    page.goto("/app/invoices")
    page.get_by_role("button", name="New invoice").click()
    page.get_by_label("Customer").fill("Ada")
    page.get_by_label("Amount").fill("15.00")
    page.get_by_role("button", name="Create").click()
    expect(page.get_by_role("row", name=re.compile("Ada"))).to_be_visible()
```

- **Locators** by role, label and text (`get_by_role`, `get_by_label`, `get_by_text`), with `exact=True` where two
  names share a word. A CSS selector only for a structure that has no name.
- **Assertions** with `expect(locator)`: `to_be_visible`, `to_have_text`, `to_have_value`, `to_have_count`,
  `to_be_focused`. They retry until the state arrives; `assert locator.inner_text() == …` does not.
- **Never wait for a time.** No `wait_for_timeout`, no `time.sleep`. `page.wait_for_function` breaks on the page's
  CSP (it uses `eval`); read a value with `page.evaluate(...)` inside an `expect` or a short loop.
- **Data** for a test is made through the program: a command with `run(server, ...)` or a call of the API with the
  session's CSRF token, as `_call` in `tests/browser/test_journeys.py` does. Names carry the test's own word, so that
  tests on the same `serve` do not see each other's records.
- **Two accounts** are two browser contexts: `watched(browser, server)` for the second, signed in through its own
  page. A change one makes and the other sees is the test of polling and of 412.
- **Markers:** every browser test is `heavy`. It is also `serial` when it changes what all servers share, such as the
  built `sw.js`; then it runs alone at the end.
- **A new view** of the program gets its address in `PROJECT_PAGES` (`tests/support/project_pages.py`, a file of the
  project; `APP_PATHS` in `tests/support/browsing.py` takes it in); a structural test fails when a view the router
  opens by a fixed address is missing there.

## 6. The look

The visual comparison (`tests/browser/test_screens.py`) keeps one reference image per screen and architecture. After
a meant change of the look, write them anew with
`scripts/dev pytest tests/browser/test_screens.py --update-screenshots`, then open every changed image before it is
committed: a reference updated without looking makes the comparison prove nothing. An image that differs lands in
`frontend/reports/screenshots/<architecture>/` with its changes in red. A screen of a new view joins the comparison
when the change is meant to be watched. axe checks every view of `APP_PATHS` and `PROJECT_PAGES` anyway (its color rule is left to the
pixel measurement); the browser tests measure the contrast of every text of the workbench as drawn, and its focus
rings, in pixels; the token pairs of the theme are checked by the build and the start (UI-11, UI-14, `aquarium-ui`).

## 7. Debugging a red browser test

Run the one test alone (`scripts/dev pytest -n 0 tests/browser/test_<name>.py::test_<case>`). The failure names the
locator and what it found instead. A console error names the message, a CSP violation the blocked source. For more,
let the test take a screenshot at the point of doubt (`page.screenshot(path=...)` into a folder under `.git/`, which
no check sees) and remove it again; the search for a cause is in `aquarium-debugging`.
