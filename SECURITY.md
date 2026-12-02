# Security policy

This is the security policy of the Aquarium template. A program built from it has a policy of its own, which its
setup step writes; this file stays behind in the template.

## Reporting a vulnerability

Please report a vulnerability privately, never in a public issue, discussion or pull request: on GitHub, open the
tab **Security** of this repository and choose **Report a vulnerability**, or go straight to the
[form for a new advisory](https://github.com/unclefish870/aquarium-template-docker-python/security/advisories/new).
Only you and the maintainers see the report and everything said about it until a fix is out.

Please include what you can:

- the version: the line of `aquarium --version`, or `[standards].version` in `config/build/targets.toml` of a project
  built from the template;
- the affected part: a file, a command, an endpoint, a setting;
- how to reproduce it, best as one command or a short script, and on which architecture (x86-64 or ARM64);
- what someone gains by it, and under which conditions.

Leave out real secrets and other people's data; a placeholder shows the same. Test only on an installation of your
own.

## What happens then

1. You get a confirmation that the report arrived. There is no fixed response time; the maintainers answer as soon as
   they can.
2. The maintainers check the report and talk it through with you in the private advisory, with questions where
   something is unclear.
3. The fix is made in private, together with a test that shows the fault and fails without the fix.
4. A new release brings the fix and its notes, and the advisory is published, with a CVE where it applies. You are
   named as the one who found it, if you wish.

A project built from the template takes the fix with `scripts/update_standards`; a change to the code of the
foundation comes as migration notes in the release, and the project's agent carries it out as a step of its own
([docs/build.md](docs/build.md#standards-updates)).

## Supported versions

| Version | Security fixes |
| --- | --- |
| the newest release, from v1.0.0 on | yes |
| an older release | no: update to the newest release first |
| before v1.0.0 | no: these were never released |

A fix always comes as a new release on top of the newest one; older releases get no fixes of their own.

## What belongs here

- the code of the template: Aquarium Core and the program in `src/` and `frontend/`;
- the image and its build: `Dockerfile`, `compose.yaml`, the toolchain and its checksums (`config/build/targets.toml`);
- the scripts in `scripts/` and the workflows in `.github/workflows/`;
- the rules and skills in `.agents/skills/`, where following them leads an agent to an insecure program.

**Elsewhere:**

- A vulnerability in a program built on Aquarium goes to the people who publish that program. If it lies in a part
  that comes from the template, please report it here as well.
- A vulnerability in a package the template uses goes to that package's project. If it is already public and the
  template only needs a newer version, an ordinary issue is enough.
- The limits named in [docs/security.md](docs/security.md#known-limits) and
  [docs/troubleshooting.md](docs/troubleshooting.md#limits), and the advisories listed with their reason under
  [Accepted advisories](docs/security.md#accepted-advisories), are known; a report on them is welcome when you find a
  way they reach further than described.

## How the template is protected

The threat model in [docs/security.md](docs/security.md) names every input with its danger, the countermeasure, and
the code and test that prove it. How every file of the image is pinned and checked is in
[docs/build.md](docs/build.md#why-the-image-brings-everything).
