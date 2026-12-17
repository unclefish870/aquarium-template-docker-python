# ADR 0014: Building blocks, shipped and removed

Status: accepted · Decided by: owner · Related: BLK-01, BLK-02, SET-03, SET-04

## Context

Larger programs share most of their needs, but not all: a second factor at sign-in, encrypted backups, access from
outside, an external database, an installable app, a dashboard. Built anew in each program, each would come out a
little differently.

## Decision

Everything the template ships is either the base, always present, or a building block. A building block is shipped
ready and tested, and the setup step removes it, with its code, tests, packages and texts, when a program does not use
it. It is asked for in planning when it is the user's wish, or kept by need when the program's functions call for it.
Every file of the repository has exactly one owner, the base or one block; what belongs to the template only, such as
its README, its release automation and the rules for developing Aquarium, is removed in the setup step too.

## Why

Shipping every block ready and removing the unused ones is faster and more consistent than building each from scratch,
and every block is tested in the template. The two kinds put each question where it can be answered.

## Rejected alternatives

- Generate blocks on demand: generated code differs from session to session.
- Tiers instead of blocks: tiers bundle needs that do not belong together.
- Ask for every block: the user would decide on tools for functions the program may not have.

## Consequences

Markers in shared files mark what belongs to a block, and tests run on pruned copies of the template to show that the
removal leaves a working program.
