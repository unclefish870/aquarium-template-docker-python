# ADR 0011: Packages before custom code, and the Aquarium Edition

Status: accepted, in part superseded by [ADR 0018](0018-change-a-package-when-a-fix-around-it-is-not-enough.md) (when a
package itself is changed) · Decided by: owner · Related: STK-02, STK-07, STK-08, ARC-15

## Context

A program that has to run for years depends on every package it uses, and on every line of its own. Agents write
code quickly, which makes it tempting to write what a package already does.

## Decision

A tool is chosen in four steps. **Proven first:** where a finished, maintained package solves the problem, it is
used, by its rule of use; popularity alone is never the reason, what counts is stability, reliability, how much of the
machine it needs, and speed. **Fit it instead of rebuilding it:** where a package has a limit or a bug for this kind
of program, it stays exactly as its authors publish it, and Aquarium's own code around it closes the gap, with tests;
such a package is marked **Aquarium Edition**. **A fair chance:** a young or imperfect package that does the right
thing gets its chance, with the code and tests that make it safe. **A clear point for custom code:** only where no
package fits, or fitting one would cost more, Aquarium writes its own, and that part carries a name. For each purpose
there is one tool, and blocked tools name what to use instead.

## Why

A package that many people run carries their fixes; code of one's own carries only its own. Keeping a package
unchanged keeps its updates possible, and a gap closed outside it stays visible and tested.

## Rejected alternatives

- Fork and patch a package: every update becomes a merge, and the change hides inside someone else's code.
- Always the most popular package: popularity says little about a program that runs for years on a small machine.
- Write everything: every line is one more to test and maintain.

## Consequences

The stack has a purpose table with a rule of use for every tool. Aquarium Core is the one place of larger custom code,
built where no package did the job. The programs follow the same steps and record every tool beyond the stack.
