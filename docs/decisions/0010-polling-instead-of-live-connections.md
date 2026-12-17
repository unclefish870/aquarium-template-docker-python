# ADR 0010: Polling instead of live connections

Status: accepted · Decided by: owner · Related: UI-02

## Context

The web app shows progress, states and new events. Live connections such as WebSockets or Server-Sent Events are the
usual way to push them.

## Decision

The web app polls the program's own API, with ETags, every few seconds while a view is visible. Streams the program
answers to its callers pass through the Steward like every other response.

## Why

With several processes, live connections need a shared channel between them, which would be another service, and each
connection would tie up a thread. Progress every few seconds does not need them, and a poll with an ETag costs almost
nothing while nothing changes.

## Rejected alternatives

- WebSockets or Server-Sent Events for the interface: a shared channel layer such as Redis, and a thread per
  connection.
- One shared worker in the browser that polls for every tab: hidden tabs pause anyway, and it needs a fallback and a
  second data path.

## Consequences

The interface shows a change after at most one polling interval. The polling, the merging of identical requests and the
refresh after a change are done once, by the data layer of the app.
