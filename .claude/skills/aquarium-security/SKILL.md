---
name: aquarium-security
description: "Keeping an Aquarium program and its data safe: the threat model (input to a sink), built-in protections and how modules use them (tool runner, file gateway, outgoing, transfer, secrets reader, Sealer, catalog rights), secrets of agent and program, rights checked on the server, web protections, reverse proxy, HTTPS, supply chain, audit advisories, security gate (docs/security.md), security review of a change, dangerous commands (delete, rewrite history, publish). Use when: a change touches input from outside, files, tools, the network, secrets, accounts, roles or rights, a page or API address, a dependency, a workflow or the container; a security check or audit fails; reviewing a change for security; about to delete, reset, force-push or publish. Not for: where data lives and backup encryption (aquarium-data), a command's use case (aquarium-backend), outside access and MCP (aquarium-external-access), the image (aquarium-container), packages and Dependabot (aquarium-stack), a milestone review (aquarium-review)."
license: MIT
metadata:
  version: "1.5.0-rc.2"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-security (pointer)

The skill `aquarium-security` lives in `.agents/skills/aquarium-security/`. Read `.agents/skills/aquarium-security/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
