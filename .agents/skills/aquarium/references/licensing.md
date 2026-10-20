# Licensing (LIC)

The program's own license, which third-party licenses may be used and how, and how compliance is documented. Load this
file whenever a dependency or tool is added, and for every release. This is the usual interpretation of the FSF FAQ
and common practice, not legal advice.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## LIC-01 Own code under MIT; copyright lines

**Rule.** The program's own code is MIT-licensed. `LICENSE` keeps the line `Copyright (c) 2026 Andreas Manz
[unclefish870]` and adds the project owner's line below it (SET-09).

**Why.** MIT is short, permissive and compatible with almost everything. The template line is required by the
template's own MIT license.

**Rejected alternatives.** "A copyleft license for the program": it would restrict users who build on it, which
contradicts the purpose of the template. "Drop the template line": violates the MIT license.

**Applies when.** Always. A converted program whose copyright holders keep a copyleft license deviates from it by ADR
(CNV-08).

---

## LIC-02 License class matrix

**Rule.** Every component, including npm packages, transitive dependencies and toolchain files, belongs to one class:

| Class | Examples | Import / link | As a separate program |
| --- | --- | --- | --- |
| Permissive | MIT, BSD, Apache-2.0, PSF, ISC, Zlib, 0BSD, public domain | yes | yes |
| Weak copyleft | LGPL, MPL-2.0 | only unchanged, as replaceable files (separate package files in the image), with license and source reference, after the user's decision (W3) | yes |
| Strong copyleft | GPL-2.0, GPL-3.0 | never | yes, with source obligation (LIC-04) |
| Network copyleft | AGPL | never | only after the user's explicit decision (W3) |
| Proprietary, licensed | – | only on the user's explicit wish, when open source is not reasonably possible; then no publication (PRI-08) | as import, if the license allows shipping |
| Unclear or no license | – | only on the user's explicit wish, when open source is not reasonably possible; then local only (PRI-08) | as import |

Development tools that are never shipped are judged by whether their license restricts publishing the project
(PRI-08). The template itself includes one weak-copyleft runtime package, `certifi` (MPL-2.0) in the `notifications`
block, approved by the owner and shipped unchanged.

**Why.** The class decides what may be combined with MIT code and shipped in a public image. A fixed matrix makes the
decision mechanical.

**Rejected alternatives.** "Judge each license individually": every agent would judge differently. "Forbid all
copyleft": GPL programs called as separate tools are legitimate and often the best tool.

**Applies when.** Every component.

---

## LIC-03 Calling a program is aggregation

**Rule.** Calling a standalone program through `subprocess` (tool adapter) is aggregation, not a derived work; the
program's own code stays MIT. Example: Exiv2 (GPL-2.0) as a command-line binary is allowed; `py3exiv2`, which links
libexiv2 into the Python process, is not.

**Why.** This is the established reading of the GPL's "mere aggregation" and lets programs use the best tools
regardless of their license.

**Rejected alternatives.** "Treat any use of a GPL program as infecting": not the accepted interpretation, and it
would exclude many essential tools.

**Applies when.** Every external program.

---

## LIC-04 Obligations when shipping a GPL binary

**Rule.** When a GPL program is shipped in the image:

1. include the full license text,
2. keep the copyright notices unchanged,
3. provide the complete source code of exactly the shipped version (in the toolchain release and attached to every
   program release),
4. publish own changes to the tool as source code,
5. include the licenses of all statically linked libraries.

**Why.** These are the conditions under which the GPL allows distribution. Meeting them is what makes shipping the
tool legal.

**Rejected alternatives.** "Link to the upstream source": upstream may remove the exact version.

**Applies when.** A GPL program is shipped.

---

## LIC-05 Evidence: notices, SBOM, base image sources

**Rule.** `THIRD_PARTY_NOTICES.md` is generated: component, version, SPDX identifier, how it is included, source
location, changes. It covers Python packages, npm packages and toolchain files. The license audit (an own script over
`importlib.metadata`, `package-lock.json` and `targets.toml`) runs in the full gates and blocks the release workflow
if a component's class is not allowed or its decision is missing. Published images come with an SBOM (syft) and with
the base image's source packages and SBOM (REL-04). The license table is drafted in the plan (`dependencies`).

**Why.** Compliance that is generated and checked does not depend on someone remembering a new dependency.

**Rejected alternatives.** "A hand-written notices file": out of date with the next update. "A third-party license
checker": a dependency for what a short script over existing metadata does.

**Applies when.** Always; blocking at releases.
