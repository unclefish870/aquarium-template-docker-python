# ADR 0001: Record the decisions of Aquarium

Status: accepted · Decided by: owner · Related: PRI-10

## Context

Aquarium is built by maintainers and their agents across many sessions. A decision that lives only in a pull request,
a commit message or a head is made again, a little differently, by the next person or agent who did not see it. The
programs built with Aquarium already keep their decisions as ADRs in `docs/adr/`; Aquarium itself had none.

## Decision

Every fundamental decision about Aquarium itself gets an architecture decision record in `docs/decisions/`, numbered
`NNNN-<slug>.md`, with its context, the decision, why, the rejected alternatives and the consequences, and a row in
[the index](README.md). A record is never rewritten to say something else: a decision that changes gets a new record,
and the old one is marked as superseded by it. The records written first were taken from the history the repository
shows: its rules, releases and documents.

A decision is fundamental when it is hard to reverse, shapes many files, or would surprise someone who did not take
it: a tool of the stack, a boundary between parts, a ground rule, a way of building, releasing or updating.

## Why

A record with its rejected alternatives answers the question before it is asked again, and it lets a later change
argue with the reasons instead of the result.

## Rejected alternatives

- Decisions only in issues and pull requests: they are found only by whoever knows where to look.
- Decisions only in the rules: a rule says what holds, not which ways were weighed and why they lost.

## Consequences

The pull request that makes a fundamental decision brings its record; [MAINTAINING.md](../../MAINTAINING.md) and the
pull request template ask for it. These records belong to the template only, like the rules for developing Aquarium:
the setup step removes them, and a program keeps its own in `docs/adr/`.
