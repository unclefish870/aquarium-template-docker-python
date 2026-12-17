# ADR 0002: One container, with everything in the image

Status: accepted · Decided by: owner · Related: CTR-10, CTR-15, PRI-15, CTR-03, REL-01

## Context

An Aquarium program runs around the clock on a home server, a NAS or a server in the cloud, often for years, often
without anyone watching. Every program has a web interface, schedules and jobs, so it is always a running service.

## Decision

A program is one container, which runs `serve` as its main process; the command line runs inside it with
`docker exec` and uses the same data. The image holds everything the program needs: Python from
python-build-standalone, the packages from their lock files, Debian packages from a fixed point in time, every tool
with its checksum. Only the `fetch` stage of the build has network access; a new version must be at least 5 days old,
except a security fix; the running container never downloads anything.

## Why

One container keeps the data, the schedules and the queue in one place, and a lock refuses a second one on the same
data. A finished image starts in seconds, runs offline, was tested as it ships, and builds the same from the same
commit as long as the sources keep their versions. The waiting time keeps out most compromised releases.

## Rejected alternatives

- A container per command or job: the schedules and the queue would need a second scheduler on the host.
- Installing at the start of the container: slow, fragile and a supply-chain risk.
- The newest versions at build time, without lock files: the image would depend on the day of the build.
- The distribution's Python or the official Python image: the version would be tied to their release.

## Consequences

A program scales with the machine it runs on, not across machines; for more, the larger size Atoll is planned. The
image is larger than one that downloads at start, and every package update is a new build. The reasons with their
honest costs are in [build.md](../build.md).
