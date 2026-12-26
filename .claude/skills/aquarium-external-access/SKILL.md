---
name: aquarium-external-access
description: "Block \"access from outside\": how catalog commands face other programs and AI agents (HTTP API /api/v1/ with bearer token, MCP tool) and the flags deciding it; personal tokens, OAuth clients, MCP connections with roles, expiry, revocation; MCP over stdio and on port 8081 with OAuth and consent; people-only mcp.* settings; the /mcp proxy; connecting AI clients (docs/mcp.md); no breaking API change in v1; API page; tests. Use when: the block is kept and a command is added, changed, renamed or removed; a command must stay inside; a script, service or AI agent should reach it; an access, token, consent or OAuth sign-in is in question; MCP or the API fails from outside (401, 403, 429, missing tool); docs/mcp.md or the /mcp proxy rules change; the API document changed after 1.0.0. Not for: restoring the block (aquarium-architecture); the catalog entry, the web app's API, outgoing calls and webhooks (aquarium-backend); sign-in, roles, secrets in general (aquarium-security); versions, changelog (aquarium-release)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-external-access (pointer)

The skill `aquarium-external-access` lives in `.agents/skills/aquarium-external-access/`. Read `.agents/skills/aquarium-external-access/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
