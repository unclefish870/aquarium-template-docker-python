---
name: aquarium-operations
description: "How an Aquarium program runs and is watched: serve and its processes (Stewards, Watcher, Scribe, Granian web workers, worker process), limits for module code (10 s per request, many threads and processes, bounded memory, resumable streams), logging (event enum, levels, fields, error IDs), the event table, /metrics, status, health, reading a running program, measuring first, the Regulator (two caps, emergency mode), scripts/doctor. Use when: writing a log call or adding an event; something is slow, times out, grows in memory, freezes or restarts; reading status, health, dir event, type error, dir metric or the container log; explaining a 503, 500 or 413 or a memory_stage warning; questions about workers, cores, memory limits, WEB_MAX_WORKERS or JOBS_MAX_PARALLEL; checking a host. Not for: image, Compose and deployment files (aquarium-container), commands, jobs, outside calls (aquarium-backend), caches and tables (aquarium-data), a reproducible bug (aquarium-debugging), gates and test depth (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-operations (pointer)

The skill `aquarium-operations` lives in `.agents/skills/aquarium-operations/`. Read `.agents/skills/aquarium-operations/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
