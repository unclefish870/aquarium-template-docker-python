# Security policy

This is the security policy of the Aquarium template. A program built from it has a policy of its own, which its
setup step writes; this file applies only to the template.

## Reporting a vulnerability

Please report a vulnerability privately, never in a public issue, discussion or pull request: on GitHub, open this
repository's **Security** tab and choose **Report a vulnerability**, or go straight to the
[form for a new advisory](https://github.com/unclefish870/aquarium-template-docker-python/security/advisories/new).
Only you and the maintainers see the report and everything said about it until a fix is out.

Please include what you can:

- the version: the output of `aquarium --version`, or `[standards].version` in `config/build/targets.toml` of a project
  built from the template;
- the affected part: a file, a command, an endpoint, a setting;
- how to reproduce it, ideally as a single command or a short script, and on which architecture (x86-64 or ARM64);
- what an attacker can achieve with it, and under what conditions.

Leave out real secrets and other people's data; placeholders work just as well. Test only on an installation of your
own.

## What happens next

1. You get a confirmation that the report arrived, as soon as the maintainers can.
2. The maintainers assess the report within 7 days and talk it through with you in the private advisory, with
   questions where something is unclear.
3. The fix is prepared in private, together with a test that shows the bug and fails without the fix.
4. The next release brings the fix and its notes, without waiting for other changes, and the advisory is published,
   with a CVE where it applies. You are credited as the reporter, if you wish.

A project built from the template takes fixes to the skills and rules with `scripts/update_standards`; a fix to the code
of the foundation comes as migration notes in the release, and the project's agent carries it out as a step of its own
([docs/build.md](docs/build.md#standards-updates)).

## Supported versions

| Version | Security fixes |
| --- | --- |
| the latest release, from v1.0.0 on | yes |
| an older release | no: update to the latest release first |
| before v1.0.0 | no: unreleased development versions |

A fix always comes as a new release on top of the latest one; older releases do not receive backports.

## What belongs here

- the code of the template: Aquarium Core and the program in `src/` and `frontend/`;
- the image and its build: `Dockerfile`, `compose.yaml`, the toolchain and its checksums (`config/build/targets.toml`);
- the scripts in `scripts/` and the workflows in `.github/workflows/`;
- the rules and skills in `.agents/skills/`, where following them leads an agent to an insecure program.

**What belongs elsewhere:**

- A vulnerability in a program built on Aquarium goes to the people who publish that program. If it lies in a part
  that comes from the template, please report it here as well.
- A vulnerability in a package the template uses goes to that package's project. If it is already public and the
  template only needs a newer version, a regular public issue is enough.
- The limits named in [docs/security.md](docs/security.md#known-limits) and
  [docs/troubleshooting.md](docs/troubleshooting.md#limits), and the advisories listed with their reason under
  [Accepted advisories](docs/security.md#accepted-advisories), are known; a report on them is welcome when you find that
  their impact goes beyond what is described.

## Checking what you downloaded

Every release carries `SHA256SUMS`, the SHA-256 of each of its attachments, and an SPDX SBOM of the base image per
architecture. The section "Verify" of each release page shows how to check the attachments against `SHA256SUMS`; the
build checks every file it takes against its entry in `config/build/targets.toml`.

## How the template is protected

The threat model in [docs/security.md](docs/security.md) names every input with its threat, the countermeasure, and
the code and test that prove it. How every file in the image is pinned and checked is in
[docs/build.md](docs/build.md#why-the-image-brings-everything).
