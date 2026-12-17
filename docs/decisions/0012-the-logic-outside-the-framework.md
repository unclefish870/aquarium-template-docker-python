# ADR 0012: Django for the web, the logic outside it

Status: accepted · Decided by: owner · Related: ARC-01, CLI-01, UI-02

## Context

A program needs accounts, sessions and security middleware that are mature, and its logic has to serve the web app,
the command line, the API and the jobs alike.

## Decision

Django serves the web: accounts, sessions, security middleware and the ORM for the internal data, with Granian as the
server. The business logic lives outside it, in modules with layers: the domain, use cases, ports, and adapters behind
the ports, wired together in one composition root. The CLI, the API and the jobs call the same use cases.

## Why

Django's parts are mature and known to many people and models. Logic that does not know where its data comes from can
be tested without I/O, is shared by every way in, and stays stable while tools and frameworks change around it.

## Rejected alternatives

- FastAPI or another small framework: accounts, sessions and their security would have to be assembled and kept up.
- Logic in Django apps: it would be tied to one interface, and the command line would need a copy of it.
- A global registry instead of a composition root: it hides dependencies and couples tests.

## Consequences

Import boundaries between the layers and modules are checked by import-linter. A new function starts in its module's
domain and use case, not in a view.
