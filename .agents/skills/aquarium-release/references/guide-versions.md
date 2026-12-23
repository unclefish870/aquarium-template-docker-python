# Versions

How every milestone gets its version: the number, the way from `0.0.0` to the version of the scope, the version step
and its tag. The binding rule is REL-08 ([rules-release.md](rules-release.md)); the milestone end is GIT-05 and GIT-07,
the commit types GIT-08 (`aquarium-workflow`), the scope PLN-19 (`aquarium-planning`). Whether a version is also
published is [guide-publishing.md](guide-publishing.md), and only in a project that publishes.

## 1. Why every milestone gets a version

A version is a fixed point the user, the agent and every later session can name: "since 0.4.0 the export works",
"go back to 1.2.3", "what changed between 1.1.0 and 1.3.0". That is worth having on one machine without anyone else
ever seeing the program. So the agent sets a version at the end of every milestone, in every variant and every mode,
without asking. It is not a release: nothing goes anywhere.

## 2. Where the version lives

- `[project].version` in `pyproject.toml` is the only place. The program reads it at runtime; the "About" page, the
  `--version` output, the image labels and the release workflow take it from there.
- The Git tag of a version is the version with a `v` in front: `1.4.0` → `v1.4.0`, annotated, with the milestone in
  its message.
- The last version is the newest tag `vX.Y.Z` (in a project that publishes, pre-release tags count too, see §6):

  ```bash
  git describe --tags --abbrev=0 --match 'v[0-9]*'
  ```

  Without a tag the project is at `0.0.0`, as the setup step wrote it.

## 3. Reading the commits

The part to raise follows a rule; the agent never takes it from a feeling, the size of the diff or the date.

```bash
LAST=$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || git rev-list --max-parents=0 HEAD)
git log --no-merges --format='%h %s' "$LAST"..HEAD                     # every subject
git log --no-merges --format='%h %s' "$LAST"..HEAD | grep -E '^[0-9a-f]+ [a-z]+(\([a-z0-9-]+\))?!:'   # breaking by '!'
git log --no-merges --format='%h %s%n%b' "$LAST"..HEAD | grep -B3 '^BREAKING CHANGE:'               # breaking by footer
```

| The commits since the last version contain | Part | In 0.x |
| --- | --- | --- |
| a `!` after type or scope, or a footer `BREAKING CHANGE:` | MAJOR | MINOR |
| a `feat`, and nothing breaking | MINOR | MINOR |
| only `fix`, `perf`, `refactor`, `docs`, `build`, `ci`, `test`, `chore`, `revert` | PATCH | PATCH |
| only `chore(playground)` | no version | no version |

- The highest line decides. One `feat!:` among forty fixes makes a MAJOR.
- A `revert` of a function that a version already had is a breaking change; a revert of something no version had
  counts as nothing.
- **Check the commits against the diff.** A commit typed `fix` that removes an option is breaking all the same; a
  `chore` that changes behavior is not a `chore`. The agent reads the changes against the public surface
  ([guide-compatibility.md](guide-compatibility.md)); the number follows the change, not the label, and the
  changelog names a break whose commit missed it in the migration section.
- The agent names the deciding commits in the milestone report: "0.5.0 because of `a1b2c3d feat(invoices): add export
  to CSV`; nothing breaking since `v0.4.1`."

## 4. From `0.0.0` to the version of the scope

| When | Version |
| --- | --- |
| after the setup step | `0.0.0` (no tag; nothing is a version yet) |
| every milestone before the closing milestone | the next 0.x by the commits: `0.1.0`, `0.2.0`, `0.2.1` …; a break is a MINOR step |
| the closing milestone of a minimal version, single modules or the full version | `1.0.0` |
| the closing milestone of a trial (walking skeleton, playground) | the next 0.x by the commits |
| the closing milestone of a pre-release (only in a project that publishes) | `1.0.0-<stage>.1`, the stage the user chose in planning |
| every milestone after that, in extension cycles | the next number by the commits |

- `1.0.0` is the promise that the public surface stays stable; from then on only a MAJOR step may break it. It comes
  with the scope the user chose, not on the agent's initiative.
- A trial that grows into a program: the extension cycle changes the scope (PLN-19), and its closing milestone
  sets `1.0.0`.
- A conversion that keeps an existing program's version starts from that version instead of `0.0.0`
  (`scripts/setup apply --version`), and goes on by the commits.

## 5. The version step

At the end of every milestone, after the positive functional check (GIT-05), as the milestone's last commit:

1. In a project that publishes, first the question of [guide-publishing.md](guide-publishing.md) §1: a pre-release
   changes the number.
2. The number by §3 and §4.
3. The changelog entry ([guide-changelog.md](guide-changelog.md)).
4. One commit, with GitHub on the milestone branch:
   - `[project].version` in `pyproject.toml` (PEP 440 for a pre-release, §6);
   - `CHANGELOG.md`;
   - the deployment files in `deploy/<target>/` when they name a fixed `X.Y.Z`, or for a MAJOR the new `X` (CTR-12);
   - "Current state" in `AGENTS.md` naming the version (GIT-12);
   - the message `chore(version): set version X.Y.Z` with `Refs: M<n>`.
5. The tag:

   ```bash
   git tag -a v0.5.0 -m "M4: Invoice export"     # without GitHub: on this commit on main
   ```

   With GitHub the pull request is merged first (GIT-07), then `git switch main && git pull --ff-only`, the tag on
   the merge commit, and `git push origin v0.5.0`. Only the one tag, never `--tags`. Pushing a tag publishes nothing.
6. In a project that does not publish, the archive of the version (CTR-14), from the image of this commit for this
   machine's architecture (`verify` builds it only when the change reached the image):

   ```bash
   docker compose build app
   docker tag "$(docker compose config --images app)" localhost/<program>:0.5.0
   mkdir -p dist && docker save -o dist/<program>-0.5.0-$(uname -m).tar localhost/<program>:0.5.0
   (cd dist && sha256sum <program>-0.5.0-*.tar > SHA256SUMS-0.5.0)
   ```

   Another chosen architecture is built and saved the same way on a machine of that architecture, or named as not
   built (REV-03). On the system: `docker load -i <program>-0.5.0-<arch>.tar`, then the new tag in its deployment
   file (`docs/installation.md`). The milestone report names the size of `dist/`; an older archive is deleted only
   after the user's yes.

The milestone report names the version and the commits that decided it. A pushed tag is never moved; a mistake found
later is fixed in the next milestone and its version.

## 6. Pre-releases (only in a project that publishes)

- **Order:** `1.4.0-alpha.1` < `1.4.0-alpha.2` < `1.4.0-beta.1` < `1.4.0-rc.1` < `1.4.0`. A pre-release belongs to
  the version it leads to; after `1.4.0` the next pre-release is of `1.5.0` or `2.0.0`.
- **Counting:** the next pre-release of the same stage raises the counter (`beta.1` → `beta.2`); the next stage starts
  at `.1`; there is no way back to an earlier stage.
- **The commits** of the next number are read from the last version that is not a pre-release: `1.3.2`, then
  `1.4.0-beta.1`, `1.4.0-beta.2`, then `1.4.0`.
- **In `pyproject.toml`** by PEP 440:

  | SemVer (tag without `v`, image tag, changelog) | PEP 440 (`pyproject.toml`) |
  | --- | --- |
  | `1.4.0-alpha.1` | `1.4.0a1` |
  | `1.4.0-beta.2` | `1.4.0b2` |
  | `1.4.0-rc.1` | `1.4.0rc1` |

- Between pre-releases commands and settings may still change; user data is migrated all the same (DAT-04).

## 7. Examples

| Last version | Commits since | Next |
| --- | --- | --- |
| – (`0.0.0`, M1 with the setup step) | `chore: set up …`, `feat(invoices): …` | `0.1.0` |
| `0.1.0` | `fix(db): …`, `docs: …` | `0.1.1` |
| `0.3.2` | `refactor(cli)!: rename the object …` | `0.4.0` |
| `0.6.0` | closing milestone of the full version | `1.0.0` |
| `1.3.2` | `feat(invoices): …`, `fix: …` | `1.4.0` |
| `1.3.2` | `feat(api)!: …` with `BREAKING CHANGE:` | `2.0.0` |
| `1.3.2` | only `chore(playground): …` | no version |
| `1.3.2`, a project that publishes | `feat: …`; the user wants a beta | `1.4.0-beta.1`, a later milestone `1.4.0-beta.2`, `1.4.0-rc.1` or `1.4.0` |
