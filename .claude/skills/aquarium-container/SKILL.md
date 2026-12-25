---
name: aquarium-container
description: "The image and environment of an Aquarium program: Docker on each host, the multi-stage Dockerfile (only fetch has network), adding a Debian package, tool or model file, the toolchain and mirrored base image, compose.yaml and its run settings (variables, secrets, volumes, user IDs, hardening), the dev container and scripts/dev, deployment files (Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS, Docker Compose) and their start test, multi-arch images, delivery. Use when: changing the Dockerfile, .dockerignore, a Compose file, .devcontainer/ or config/build/targets.toml; adding anything the image must contain; adding a variable, a secret, a port or a mounted folder; writing or changing a file in deploy/; the build, dev container or container start fails; helping a user set up Docker on Windows, macOS or Linux. Not for: run time, logs, health, capacity, doctor (aquarium-operations), choosing a package or tool (aquarium-stack), where data lives in /config and /data (aquarium-data), publishing (aquarium-release)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-container (pointer)

The skill `aquarium-container` lives in `.agents/skills/aquarium-container/`. Read `.agents/skills/aquarium-container/SKILL.md` now and follow it,
including the files it names.

Do not add rules here.
