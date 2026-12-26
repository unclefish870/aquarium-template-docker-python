# Licenses

How the agent helps choose the program's license, finds and judges the license of every component, records it, and
reads the license audit. The binding rules are LIC-01 to LIC-05 in [rules-licensing.md](rules-licensing.md) and
PRI-08 in `aquarium-main`. This is the usual reading of the licenses and of common practice, not legal advice; say so
when the user asks for a legal judgment.

## 1. The program's own license

The mandatory item `license` (PLN-05) is the user's choice. The agent recommends MIT and explains the others in their
consequences, never in legal terms only:

| License | What it means for the user |
| --- | --- |
| MIT | anyone may use, change and sell the program, also closed; only the copyright line and the text must stay |
| Apache-2.0 | like MIT, plus an explicit patent grant and a `NOTICE` file that others must pass on |
| GPL-3.0 | whoever passes the program on, changed or not, must pass on the source under the GPL too |
| AGPL-3.0 | like the GPL, and also when others only run it as a service over the network |
| proprietary (`LicenseRef-Proprietary`) | nobody may use it without the user's permission; the image and the repository stay the user's to share or not |

Every one of them is possible, because every tool of the package is permissive or allowed under its conditions. The
setup step writes `LICENSE` with the full text and the owner's copyright line (SET-09), the SPDX identifier into
`pyproject.toml` and the image's labels. The notice of the Aquarium template ("Aquarium template, MIT, Copyright (c)
2026 Andreas Manz [unclefish870]") stays in `THIRD_PARTY_NOTICES.md` and in the license collection of the image,
whatever the program's license is; the page "About" shows the program's license, "Built with Aquarium" and every
third-party license (LIC-01). A converted program whose copyright holders keep a copyleft license follows CNV-08
(`aquarium-conversion`).

## 2. Finding a component's license

The class decides; the class needs the license, and metadata is not always right. Look in this order and stop when the
license is certain:

1. **The package's metadata:** `License-Expression` or `License` and the classifiers of the wheel (`*.dist-info/METADATA`),
   the `license` field of `package.json`. A plain "BSD" or "GPL" without a version is not certain yet.
2. **The license file** shipped with the package (`*.dist-info/licenses/`, `LICENSE*` in the npm tarball) and the
   headers of its source files.
3. **The repository at the tag of the version**, its README, earlier tags and commits (a license can change between
   versions).
4. **Other packagings:** Debian's `copyright` file, conda-forge's recipe, Fedora's spec; they record what they found.
5. **The author's own pages.**

Record what was found and where: an entry `[[metadata_override]]` in `config/build/licenses.toml` with the license as
SPDX expression and `evidence` naming the file and its place (§4). A component with **no license at all** belongs to
its author with all rights reserved: it is not taken, also not from a registry. The way out is a request to the author
for a license or a written permission (sent by the user, never by the agent), else a replacement, else custom code
written from the function, never from the foreign code. Only on the user's explicit wish, when no open-source way is
reasonable, does such a component go in, and the agent advises against publishing the program (PRI-08).

A dual license ("MIT OR Apache-2.0") is read as the user may choose; the more permissive branch decides the class. An
`AND` means both apply; the stricter decides.

## 3. Judging it

| Class | In the program (import, link, bundle in the browser's files) | Shipped as a separate program | In development only |
| --- | --- | --- | --- |
| Permissive (MIT, BSD, Apache-2.0, ISC, PSF, Zlib, 0BSD, Unlicense, CC0 …) | yes | yes | yes |
| Font (OFL-1.1) | as font files, unchanged, with the text; never sold alone; a changed font without its reserved names | yes | yes |
| Weak copyleft (LGPL, MPL-2.0, EPL-2.0) | only unchanged and replaceable (a package file of its own in the image), with license text and source reference, after the user's decision (W3) | as Debian's package, or from its vendor with its source archive in the release and an approval (LIC-04) | yes; the audit does not ask |
| Strong copyleft (GPL) | never | as Debian's package, whose source the release carries, or from its vendor with its source archive in the release (LIC-04) | yes, when it does not restrict publishing the project |
| Network copyleft (AGPL) | never | only after the user's explicit decision (W3), as Debian's package or from its vendor with its source archive in the release (LIC-04) | refused by the audit |
| Not open source, unclear, none | only on the user's explicit wish; publishing advised against (PRI-08) | the same | a good reason and the user's consent |

- **Calling a program is aggregation (LIC-03):** a GPL program behind the tool runner leaves the program's code under
  its own license. A Python binding that links the GPL library into the process does not: Exiv2 as a program is
  allowed, `py3exiv2` is not. Shipped in the image, the program comes from Debian (`exiv2`), whose source package the
  release carries; a copyleft program from its vendor needs its source archive in the release (LIC-04).
- **What reaches the browser counts as shipped:** an npm dependency whose code goes into the built files is judged like
  a runtime package; a build or test tool is development only.
- **The whole tree counts:** a permissive package that pulls in a GPL one is a GPL problem. Look at the transitive
  packages (`uv tree --package <name>`, `npm ls --all <name>`) before deciding.
- **A Debian package** brings its licenses from its `copyright` file; the inventory reads them per architecture
  (`config/build/debian_runtime.toml`). Prefer Debian's package for a system library or program when Debian has a
  version that fits: its license and source come with the inventory and the sources attachment of the release.

## 4. Recording it in `config/build/licenses.toml`

| Entry | When | Fields |
| --- | --- | --- |
| `[[metadata_override]]` | the metadata is missing, vague or wrong | `ecosystem` (`python`, `npm`), `name`, `license` (SPDX), `source`, `evidence` (which file, where) |
| `[[approved_weak_copyleft]]` | a weak-copyleft package or vendor program at runtime, after the user's decision | `ecosystem` (`tool` for a vendor's program), `name`, `license` exactly as the package states it, `source` (its repository), `reason` |
| `[[native_wheel]]` with `[[native_wheel.bundle]]` | a compiled runtime wheel without an SBOM of its own; `scripts/update_toolchain update` stops until it has one | `name`, `version` (exactly the locked one), `evidence` (how the wheel is built); per library it compiles in: `name`, `version`, `license`, `source`, `text_url`, `text_sha256` |
| `[[user_decision]]` | the user keeps a component against LIC-02 or without meeting a duty of its license, after the agent's warning (PRI-08) | `ecosystem`, `name`, `version` and `license` as the audit reads them, `duty` (what is not met), `decided` (date) |
| `[[extra_notice]]` | a notice that also covers something else (Tabler's covers the offline reference) | `ecosystem`, `name`, `note` |

Entries of a building block stand between its block markers, so that `scripts/prune` removes them with it. An
approval holds for the license it was given for: when a new version states another license, the audit asks again.

The policy lists in `[policy]` (`permissive`, `font`, `weak_copyleft`, `strong_copyleft`, `network_copyleft`) sort
SPDX identifiers into classes. A permissive license missing from `permissive` may be added with its identifier from
the SPDX list; a list is never extended to let a stricter license pass as a looser class.

## 5. The inventory, the notices and the audit

`scripts/licenses generate` writes, from one inventory, `THIRD_PARTY_NOTICES.md` and the list of the page "About" among
the shipped documents in `reference/seed/`: every Python and npm package that is shipped, the tools and files of
`targets.toml`, the Debian runtime packages, what the runtime wheels and CPython compile in, and the Aquarium template.
It reads only the repository and the dev container, so it gives the same result on every machine. `scripts/licenses
audit` (in `scripts/gates verify` and `full`, and blocking the release workflow) checks every component against the
policy:

| Message | Meaning | What to do |
| --- | --- | --- |
| `unknown or missing license …` | the metadata gives no SPDX class | §2, then a `[[metadata_override]]` with evidence |
| `weak copyleft requires an entry … [[approved_weak_copyleft]]` | a weak-copyleft package reaches the image | ask the user (W3); on yes the entry, on no another package |
| `the approval … is for 'X', the package now says 'Y'; decide again` | an update changed the license | read the new license, ask the user again when the class changed |
| `weak copyleft requires a source reference`, `… license text missing` | the approval or the package lacks what LIC-05 ships | add `source`; a package without its license text needs the text from its repository at the tag |
| `strong copyleft may not be imported or bundled` | a GPL package at runtime or in the browser's files | remove it; the function through a separate program (LIC-03) or another package |
| `network copyleft is refused` | an AGPL component | remove it |
| `a copyleft program from its vendor needs its complete source in the release` | a vendor's program under GPL, LGPL, MPL or AGPL without its source archive | its source with `scripts/update_toolchain add --kind source` (`aquarium-container` §4), or a program under a permissive license or Debian's package |
| `its source … is for version …` / `… must go into the sources attachment` | the program was updated, or its source entry was changed by hand | the source of the shipped version with `add --kind source` (the old one goes) |
| `stale source archive` | a source archive whose program is no longer shipped | remove its entry from `config/build/targets.toml` |
| `warning: … kept by the user's decision of …` | a component the user decided to keep against its license (PRI-08) | nothing; it blocks nothing. Before a push or release the agent repeats the warning once |
| `the user's decision … is for A (X), now B (Y); decide again` | the component changed version or license since the decision | name the duty again and ask the user; on yes update the entry, on no the compliant way |
| `stale [[user_decision]]` | the component is gone or now meets its license | remove the entry |
| `stale [[native_wheel]]` / `stale [[approved_weak_copyleft]]` | the package is no longer shipped | remove the entry |
| `[[native_wheel]] … is for A, uv.lock has B; check what the new wheel compiles in` | a compiled wheel was updated | read the new wheel's build (its CI, its bundled libraries), update `version`, the bundles and their text checksums |
| `THIRD_PARTY_NOTICES.md is out of date`, the same of the shipped documents | a package changed without a new generate | `scripts/licenses generate` |

Published images also get an SBOM (syft) and the base image's source packages (REL-04, `aquarium-release`).

## 6. Shipping a GPL program

When a program under the GPL goes into the image (as a Debian package, or from its vendor with its source archive,
LIC-04):

1. its full license text in the image's license collection;
2. its copyright notices unchanged;
3. the complete source of exactly the shipped version in the sources attachment of every program release
   (a Debian package's source comes with the Debian sources automatically; a vendor's program gets it with
   `scripts/update_toolchain add --kind source`, `aquarium-container` §4);
4. any changes made to it published as source (better: no changes, only a wrapper);
5. the licenses of every library it links statically.

A link to the upstream source is not enough: upstream may remove that version. How the file and its license reach the
image is `aquarium-container` §4.

## 7. Development tools and the publication

A tool that is never shipped (a linter, a test runner, a generator) is judged by one question: does its license
restrict publishing the project? GPL and weak-copyleft development tools are fine; a tool whose license forbids
publishing or use in another product needs a good reason and the user's consent (PRI-08). The `permissions` item of the
plan follows the strictest component: for a component that forbids publication the agent advises keeping the project
local or private. Whether to publish anyway is the user's decision (PRI-08); a shipped component kept against its
license is a `[[user_decision]]` and a warning of the audit.
