# ADR 0018: Change a package when a fix around it is not enough

Status: accepted · Decided by: owner · Related: STK-08, REL-03, LIC-02, ADR 0011

## Context

[ADR 0011](0011-packages-before-custom-code.md) left every package exactly as its authors publish it and closed each gap
with code around it. Some problems sit so deep inside a package that code around it cannot solve them, or only with a
workaround that is larger and more fragile than the change itself. Leaving such a problem in Aquarium until the authors
solve it is no answer for a program that has to run for years.

## Decision

A correction goes into Aquarium's own code around the package first. The package itself is changed when that does not
solve the problem, when it would take far more effort than the change in the package, or when the problem can only be
solved inside. The license of the package must allow changing it and passing it on; otherwise it stays unchanged.

The change is one small patch on the unchanged source, with a test that fails without it. The changed package has its
own version label and a note of the change beside its license, and comes from the toolchain of Aquarium's own release,
never from the registry. The change is offered to the authors, and once they have it, Aquarium returns to their package.

## Why

Code around a package keeps its updates simple, so it stays the first choice. Where it fails, a few changed lines in one
visible patch are easier to test, to review and to take back than a large workaround. A release of its own keeps the
changed package available with a fixed checksum, and nobody confuses it with the original.

## Rejected alternatives

- Never change a package: a known problem would stay in every program until someone else solves it.
- Change it only when nothing around it can technically work: it forces large workarounds where a small patch does.
- Change it right away: every update becomes a merge, also where a few lines around the package would do.
- Copy its code into Aquarium: the origin, the license and the updates get lost.

## Consequences

`config/build/patches/` holds the patches, and [build.md](../build.md#self-provided-packages) lists each changed package
with its reason and the condition for the way back. Every update of such a package checks whether its patch is still
needed. The programs built with Aquarium follow the same rule (STK-08).
