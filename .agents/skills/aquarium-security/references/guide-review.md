# Security review and the security gate

How to review a change for security, how to write and verify a finding, and what to do when the security gate stops.
The binding rules are SEC-01 and SEC-13; the milestone review around it is in `aquarium-review`.

## 1. Scope

- **A change** (a step, a diff): review the code the diff touches and every path that reaches it; say what was left out
  because it is outside the diff.
- **A milestone, a release, the closing milestone:** every pass below over the whole program, then the walk through
  `docs/security.md` (SEC-13).
- **Read only while reviewing.** No fix, no reformatting, no package installed, no data changed until the report is
  done; fixes come afterwards as steps of their own, each with its test first. Mixing both hides what was found.

## 2. Context first

Write down the entries, who calls, the data stores, the jobs, the services called, the tools and the trust boundaries
(guide-threats.md §1). No findings yet; the picture decides where to look.

## 3. The passes

Run them in this order; each looks for one kind of failure and reports what it inspected, also where it found nothing.

| Pass | Question | Where to look here |
| --- | --- | --- |
| 1. Input to sink | Does a value from outside reach a sink without the defence that sink needs? | new adapters, wrappers, `UploadPurpose`s, parsers; the search below |
| 2. Sign-in and sessions | Is something reachable without a sign-in, or does a session outlive what ended it? | changes to `PUBLIC`, `middleware.py`, `sign_in.py`, session settings; new views outside the catalog |
| 3. Who may do what | Is ownership or role checked on the server, on every way, before the effect? | new catalog entries and their flags; use cases with records of accounts; lists, exports, batches, jobs, schedules (guide-access.md) |
| 4. Secrets and sensitive data | Can a secret or personal data reach a log, an answer, an error, an export, the repository, the image? | `os.environ`, new Docker secrets, `Sealer` purposes, `Kind.SECRET`, log calls with values, error values, results, test data, `.env`, Compose files |
| 5. Configuration | Does a setting, a default or a difference between development and production weaken a protection? | `DEBUG`, CSP, CSRF, hosts, proxies, cookies, `verify`, ports in Compose, new settings without limits, a missing value that falls back to something unsafe instead of stopping |
| 6. Dependencies | Is a new package needed, pinned, from the one index, free of install scripts; does a parser, crypto or network package sit on a path from outside? | `pyproject.toml`, `uv.lock`, `frontend/package.json`, `package-lock.json`, `targets.toml`, workflows |
| 7. Traces | Could an incident be reconstructed: what happened, to what, by whom, in which request or job? | events for refusals and failures, the audit flags of changing commands, request IDs, swallowed errors in jobs |

The search of pass 1 lists the usual sinks in the paths of the change (a module, or the files of the diff); the
platform has many hits by design, because it is where these things are kept. Each hit is a place to trace, not yet a
finding:

```bash
git grep -nE 'subprocess|shell=True|os\.system|eval\(|exec\(|pickle|yaml\.load\(|\.raw\(|\.extra\(|text\(f|mark_safe|format_html|csrf_exempt|verify=False|os\.environ|(^|[^._a-zA-Z])open\(' -- src/app/modules/photos
git grep -nE 'v-html|innerHTML|outerHTML|eval\(|new Function|document\.write' -- frontend/src
git grep -nE '\|\s*safe' -- 'src/*.html'
```

Never claim a known vulnerability of a package from memory: pip-audit and the npm audit report what is known; anything
else is a question naming `package@version`.

## 4. When the security gate stops

| Stopped by | Do |
| --- | --- |
| a ruff `S` rule | fix the code (a list instead of a string, `secrets` instead of `random`, `tempfile`); a `noqa` only where the rule is wrong for this line, with the reason (`# noqa: S105 - an event's name, no secret`) |
| gitleaks | a real secret: the leak procedure (guide-secrets.md §8). A test value: build it from parts. Never a broad allowlist |
| `git check-ignore .secrets/` | the ignore entry was removed or overridden: restore it before anything else |
| pip-audit | the decision tree below |
| npm audit | the decision tree below |

**An advisory of a Python package:**

1. A fixed version exists that the lock can take: update that one package as `aquarium-stack` describes. A security
   update may skip the five days' wait for that package alone, with its reason in `records/decisions.md`.
2. No fixed version: find whether the program takes the affected path. If it never does, and a test of the
   repository proves it, add a `[[python_exception]]` to `config/build/audit_exceptions.toml` with the advisory's ID,
   the package, the reason, the test (`guard`) and a review date, and a row under "Accepted advisories" in
   `docs/security.md`.
3. The program takes the path, or no test can prove it does not: the package is replaced or the feature is changed.
   That is the user's decision (AUT-02 W2), with the options and their cost.

**An advisory of an npm package:**

1. A fixed version the depending packages accept: update it (`npm install --save-exact` in the dev container).
2. Otherwise it passes only as an `[[exception]]` when every condition of SEC-13 holds: low, or moderate in a package
   only development and build use (not reported by `npm audit --omit=dev`, and none of the packages whose code goes
   into the browser's files), never run on input from outside, with the reason, a review date and the row in
   `docs/security.md`.
3. Above that: the user decides between replacing the package and waiting, with the risk named.

Never: `npm audit fix --force` (it downgrades packages to old major versions), a lower audit level, an `overrides`
entry that breaks the tool, an exception without a review date.

## 5. A finding

Every finding has this form, in the review's report or in `records/`:

```yaml
id: S3-F2                       # pass and number
title: Another account reads a photo's file through its ID
status: confirmed               # candidate, confirmed, unverified, rejected
severity: high                  # critical, high, medium, low, info
confidence: high
location: src/app/modules/photos/application/use_cases/show_photo.py:41
entry: GET /api/v1/type/photo?photo=<id>, role operate
evidence: the use case loads the photo by its ID and returns its file without comparing the owner
controls_checked: the catalog grants type_photo to operate; no owner check in the use case or the store
failure: account B passes the ID of A's photo and receives A's file
impact: every operate account reads every private photo
fix_direction: the owner check of guide-access.md §2 before loading the file
verification: test_an_account_types_only_its_own_photos
needs_context: null             # or the exact file, setting or fact that would decide it
```

A suspicion is not a finding until the trigger and the bad result can be stated. Without a line number, name the
function and lower the confidence.

## 6. Verify before reporting

Go through every candidate once more, as its adversary:

1. **Find the code again.** A citation that does not match the code is rejected.
2. **Try to disprove it:** a check upstream, a filter in the store, a database constraint, a transaction, the
   middleware, a test that proves the opposite. If the defence closes the path, reject it and cite where.
3. **Unseen pieces:** if the answer depends on code, configuration or a deployment fact that is not visible (the
   proxy in front, the user's NAS), mark it `unverified` and name exactly what would decide it.
4. **Merge duplicates** across passes; keep the clearest form.
5. **Re-score conservatively.** Verifying adds no new findings; a new suspicion starts its own trace.

## 7. Severity

| Severity | When |
| --- | --- |
| critical | a concrete, reachable path to: running code, a broad bypass of rights, compromise of the program's secrets, large or irreversible loss of data |
| high | a real failure of security or correctness, reachable under realistic conditions, with substantial harm |
| medium | needs conditions, or harms a limited part |
| low | a local weakness with little harm |
| info | defence in depth, no harmful failure shown |

Critical needs the concrete path from the visible code; a chain of assumptions is at most medium and `unverified`.

## 8. The report

1. Findings by severity, confirmed first, each in the form of §5.
2. Unverified ones with the missing piece.
3. Rejected ones in one line each, with the code that disproves them.
4. Coverage: each pass, what it inspected, what was clean.
5. The tests that are missing: for each confirmed finding, and the most important ones a pass noticed.
6. Rows to add to `docs/security.md`, and known limits.

Never "secure", "safe" or "production-ready" as a verdict: say what was checked, what was found, and what stays open.
