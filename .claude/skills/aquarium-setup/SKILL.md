---
name: aquarium-setup
description: "The setup step M1-S1 that turns the template into the user's project: the start check, scripts/setup check and apply from the approved plan with its flags, report and leftovers, pruning blocks, template-only files, pointer files and interface languages, decoupling toolchain and base images per Git variant, LICENSE and copyright line, the program name and the ASCII banner, the deployment files, the documentation skeleton, AGENTS.md and records/, the gates and the one setup commit. Use when: the plan is approved and M1-S1 starts; running scripts/setup or scripts/prune for the setup; a setup step stopped halfway or ended red; drawing the banner; the program is renamed; another machine of a local project needs its kept images. Not for: planning and the mandatory items (aquarium-planning); what differs in a conversion's setup step (aquarium-conversion; load both); removing or restoring a block later (aquarium-architecture); deployment files in detail (aquarium-container); later steps (aquarium-workflow)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-setup (pointer)

The skill `aquarium-setup` lives in `.agents/skills/aquarium-setup/`. Read `.agents/skills/aquarium-setup/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
