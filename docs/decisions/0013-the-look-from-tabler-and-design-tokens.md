# ADR 0013: The look from Tabler, shaped by design tokens

Status: accepted · Decided by: owner · Related: UI-06, UI-12

## Context

Every program has a web app with many screens, built by agents over many sessions. Its look has to be calm, made for
application interfaces, and each program has to be able to make it its own.

## Decision

The web app is Vue with TypeScript. Its look is Tabler on Bootstrap, through Sass only: the behavior stays with Vue
and BootstrapVueNext, the look lives in the template's components, and every color, font, spacing and shadow comes
from one file of design tokens. A workbench in the development build shows every token and component with a live
example and its rule of use.

## Why

Tabler gives a calm look on top of Bootstrap, whose components and color modes are mature, and brings the parts a
program shows: cards with figures, states, empty states, timelines. One file of tokens changes the whole look in one
place, and the workbench lets agents and users check a new component against the real ones.

## Rejected alternatives

- Bootstrap alone: a plain look, and every program would build cards and states anew.
- Tabler with its own JavaScript: a second behavior system next to Vue.
- Tailwind, Bulma or Pico: a second styling system, and two ways to build every screen.

## Consequences

A program changes its look in the tokens and its components, never with Tabler's classes spread over every view. The
look the template ships is a sample; the design phase of a program replaces it.
