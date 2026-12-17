# ADR 0009: One command catalog, and fixed verbs

Status: accepted · Decided by: owner · Related: CLI-01, CLI-04, CLI-10, ADR 0004

## Context

A program has several ways in: the web app, the command line, the HTTP API and, if it wants, MCP for AI agents. Built
separately, they drift apart, and every program finds its own words for the same function.

## Decision

Every function of a program is one entry in the command catalog, with its arguments, rights and handler. The CLI, the
HTTP API, the MCP tools, the OpenAPI document and the command reference are generated from it. Every command starts
with a verb from a closed set, each verb with one fixed meaning and no alias; a further list names the verbs for
functions a program adds.

## Why

One definition behind every way in keeps them equal, and an agent that has read the command reference once knows
every program built on Aquarium. A verb that means the same everywhere is learned once, and the list for added
functions gives an agent the word before it invents one.

## Rejected alternatives

- Each way in built by hand: the web app, the CLI and the API would drift apart.
- Each program chooses its verbs: every program would speak a dialect.
- Fixed verbs only for what the template builds: every program would find its own word for a recycle bin.

## Consequences

The catalog is code, with the reasons in [ADR 0004](0004-exceptions-of-aquarium-core-to-database-first.md). Adding a
function means one entry and its handler; the rest follows.
