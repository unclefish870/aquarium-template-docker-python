---
name: aquarium-data
description: "Where every piece of data of an Aquarium program lives and how it is kept: the border between program data inside and working data outside, every piece of information the code needs in the internal databases (tables in SQLite through Django's ORM, documents in TinyDB through the Scribe, shipped reference data), the data map, tables, migrations, transactions under many writers, the files on /data through the file gateway, the external database through SQLAlchemy, caches, retention, exports, file formats, backup and restore. Use when: storing, reading or migrating data, adding a table, a document group, reference data, a folder or an external path, deciding where something lives or whether a value belongs in the code, choosing a format, touching exports, retention, backup or restore. Not for: the command, use case and job around the data (aquarium-backend), module boundaries and ports (aquarium-architecture), test levels and gates (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-data (pointer)

The skill `aquarium-data` lives in `.agents/skills/aquarium-data/`. Read `.agents/skills/aquarium-data/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
