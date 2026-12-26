# Licensing (LIC)

The program's own license, which third-party licenses may be used and how, and how compliance is documented. Load this
file whenever a dependency or tool is added, and for every release. This is the usual interpretation of the FSF FAQ
and common practice, not legal advice.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## LIC-01 The program's license is the user's choice; Aquarium stays visible

**Rule.** The user chooses the program's license (`license`, PLN-05); the agent recommends MIT and explains the
consequences of the alternatives (for example Apache-2.0, GPL-3.0, AGPL-3.0 for network programs, or proprietary).
Every license is possible: the package's tools are permissive, or weak copyleft shipped unchanged and replaceable
(LIC-02), which binds no license of the program. `LICENSE` holds the full text
of the user's license with the project owner's copyright line (SET-09); a program that is not open source is
`LicenseRef-Proprietary` in `pyproject.toml` and the image labels. The Aquarium template is a third-party component like every
other: its notice "Aquarium template, MIT, Copyright (c) 2026 Andreas Manz [unclefish870]" stays in
`THIRD_PARTY_NOTICES.md` and in the image's license collection (LIC-05), as the template's MIT license requires. The
Vue app's "About" page shows the program's name, version and license, "Built with Aquarium" and its variant with a link,
and every third-party license.

**Why.** The program belongs to the user, so its license is theirs to choose. Keeping the template's notice is what
the MIT license asks for, and the "About" page makes it visible without restricting anything.

**Rejected alternatives.** "MIT for every program": the user may have good reasons for another license. "Remove the
template's notice": violates the MIT license.

**Applies when.** Always. A converted program whose copyright holders keep a copyleft license follows CNV-08.
---

## LIC-02 License class matrix

**Rule.** Every component, including npm packages, transitive dependencies, Debian packages and the files in
`targets.toml`, belongs to one class:

| Class | Examples | Import / link | As a separate program |
| --- | --- | --- | --- |
| Permissive | MIT, BSD, Apache-2.0, PSF, ISC, Zlib, 0BSD, public domain | yes | yes |
| Font license | OFL-1.1 | yes, as font files bundled with the program: with the license text, never sold on their own, a modified font without its Reserved Font Names | yes |
| Weak copyleft | LGPL, MPL-2.0, EPL-2.0 | only unchanged, as replaceable files (separate package files in the image), with license and source reference, after the user's decision (W3) | yes, as Debian's package, or from its vendor with its source archive in the release (LIC-04) |
| Strong copyleft | GPL-2.0, GPL-3.0 | never | yes, as Debian's package or from its vendor with its source archive in the release (source obligation, LIC-04) |
| Network copyleft | AGPL | never | only after the user's explicit decision (W3), as Debian's package or from its vendor with its source archive in the release (LIC-04) |
| Proprietary, licensed | – | only on the user's explicit wish, when open source is not reasonably possible; publishing advised against (PRI-08) | as import, if the license allows shipping |
| Unclear or no license | – | only on the user's explicit wish, when open source is not reasonably possible; local only advised (PRI-08) | as import |

The matrix is what the agent proposes and what the license audit checks. A component against it, or one whose license
duties are not met, is the user's decision after the agent's warning (PRI-08): recorded as `[[user_decision]]`, the
audit reports it as a warning. The Aquarium template itself meets every duty of its licenses.

Development tools that are never shipped are judged by whether their license restricts publishing the project
(PRI-08). The template ships three weak-copyleft runtime packages, unchanged and listed under
`[[approved_weak_copyleft]]` in `config/build/licenses.toml`: `certifi` in the base, `psycopg` with the block
`external-db`, `jwcrypto` with the block `external-access`. They are approved with the
template and need no new decision. Its fonts, Geist and Geist Mono, are OFL-1.1 and shipped unchanged.

**Why.** The class decides what may be combined with the program's own code and shipped in a public image. A fixed matrix makes the
decision mechanical.

**Rejected alternatives.** "Judge each license individually": every agent would judge differently. "Forbid all
copyleft": GPL programs called as separate tools are legitimate and often the best tool.

**Applies when.** Every component.

---

## LIC-03 Calling a program is aggregation

**Rule.** Calling a standalone program through `subprocess` (tool adapter) is aggregation, not a derived work; the
program's own code keeps its license. Example: Exiv2 (GPL-2.0) as a command-line binary is allowed; `py3exiv2`, which links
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
3. provide the complete source code of exactly the shipped version (in the sources attachment of the release, REL-04, and attached to
   every program release),
4. publish any changes made to the tool as source code,
5. include the licenses of all statically linked libraries.

A program from Debian's packages (the group `runtime`) meets the third point: its source package goes into the sources
attachment. A program from its vendor meets it with its source archive: `scripts/update_toolchain add --kind source`
enters the vendor's complete source of exactly the shipped version, which goes into the sources attachment of every
release. The address of the download is no source, so the license audit refuses a vendor's program under any copyleft
license (weak, strong or network) without the archive of its version, and a weak-copyleft one without its approval
(LIC-02). The agent still prefers a program under a permissive license or Debian's package. A user who ships a
program without meeting these duties decides so after the agent's warning (PRI-08).

**Why.** These are the conditions under which the GPL allows distribution. Meeting them is what makes shipping the
tool legal.

**Rejected alternatives.** "Link to the upstream source": upstream may remove the exact version.

**Applies when.** A GPL program is shipped.

---

## LIC-05 Evidence: notices, SBOM, base image sources

**Rule.** `THIRD_PARTY_NOTICES.md` is generated: component, version, SPDX identifier, how it is included, source
location, changes. It covers Python packages, npm packages, the tools and files in `targets.toml`, the Debian runtime
packages, what is compiled into the shipped binaries (the Rust crates and libraries of the runtime wheels, the libraries
in CPython) and the Aquarium template itself (LIC-01). NOTICE files of Apache-2.0 components go into the image's license
collection, and so do the license text and source reference of every weak-copyleft library (LIC-02), for example
`psycopg` (LGPL-3.0) of the block `external-db` and `jwcrypto` (LGPL-3.0-or-later) of the block `external-access`, and
the license texts of every Rust crate and library compiled into a shipped binary. `scripts/licenses generate` writes the
notices and the directory of the page "About" among the shipped documents from one inventory; it reads only what the
repository and the dev container hold, never the running system, so the result is the same on every machine and
architecture. `scripts/update_toolchain update` writes two inventories for every image architecture. The Debian packages
come from `config/build/debian_runtime.toml`: each package with its version per architecture and the licenses its Debian
copyright file names, as SPDX identifiers (`LicenseRef-…` where SPDX has none). What the binaries compile in comes from
`config/build/bundled_runtime.toml`: for each runtime wheel with a compiled part the components of its SBOM
(`*.dist-info/sboms/`), or, for a wheel without one, the `[[native_wheel]]` entry of `config/build/licenses.toml` for
exactly the locked version, checked against the wheel's build (every library it compiles in that is not the project's
own, with its license text checked against a SHA-256); for CPython the libraries its extension modules link, read from
the full python-build-standalone archive of the same build, without the modules the runtime image leaves out (CTR-03).
Every Rust crate brings the license files it ships with (`LICENSE*`, `COPYING*`, `NOTICE*`), as MIT and Apache-2.0 ask
for in a compiled program too: from its archive on crates.io, checked against the checksum of the crates.io index (one
published without them: from its repository at the commit it was packaged from), a Git crate from its repository at the
fixed commit, a crate of the wheel's own source distribution under the wheel's license files. Equal texts are kept once,
and they stand once in the notices, the license collection and the page "About", with every component that ships them. A
missing source, a compiled wheel without its entry, an entry for another version and a component without a license text
stop the inventory; it is never written smaller. The license audit (`scripts/licenses audit`, over `uv.lock` with
`importlib.metadata`, `package-lock.json`, `targets.toml` and the policy in `config/build/licenses.toml`) runs in the
verify and full gates and blocks the release workflow if a component's class is not allowed or its decision is missing;
an approval of a weak-copyleft component holds for the license it was given for. A component the user decided to keep
against its license (`[[user_decision]]`, PRI-08) is reported as a warning and blocks nothing. Published images come
with an SBOM (syft) and with the base image's source packages and SBOM (REL-04). The license table is drafted in the
plan (`dependencies`).

**Why.** Compliance that is generated and checked does not depend on someone remembering a new dependency.

**Rejected alternatives.** "A hand-written notices file": out of date with the next update. "A third-party license
checker": a dependency for what a short script over existing metadata does.

**Applies when.** Always; blocking at releases.
