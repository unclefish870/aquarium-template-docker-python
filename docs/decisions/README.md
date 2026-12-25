# Decisions

The architecture decision records of Aquarium itself, one decision each, with its context, why, and the ways that were
rejected. How a record is written and when one is needed is in [ADR 0001](0001-record-the-decisions-of-aquarium.md).
A program built with Aquarium keeps its own records in `docs/adr/`; these belong to the template only.

| Record | Decision |
| --- | --- |
| [0001](0001-record-the-decisions-of-aquarium.md) | every fundamental decision about Aquarium gets a record here |
| [0002](0002-one-container-with-everything-in-the-image.md) | a program is one container, and the image holds everything it needs |
| [0003](0003-database-first.md) | everything the program needs while it runs lives in its databases; two exceptions, each with a record, and a test that finds what stays in the code |
| [0004](0004-exceptions-of-aquarium-core-to-database-first.md) | where Aquarium Core keeps facts in code, and why |
| [0005](0005-internal-data-in-sqlite-with-many-writers.md) | the internal data lives in SQLite, written by every process at once |
| [0006](0006-the-glass-wall-and-two-orms.md) | internal and external data are separated, each side with its own tool |
| [0007](0007-aquarium-core-supervises-its-processes.md) | Aquarium Core supervises its processes and fits them to the machine |
| [0008](0008-caches-and-jobs-without-servers-of-their-own.md) | caches on a tmpfs and jobs in the database, without a cache server or a task system |
| [0009](0009-one-command-catalog-and-fixed-verbs.md) | one command catalog behind every way in, and a closed set of verbs |
| [0010](0010-polling-instead-of-live-connections.md) | the web app polls instead of keeping live connections |
| [0011](0011-packages-before-custom-code.md) | a finished package first, fitted with code around it; custom code last |
| [0012](0012-the-logic-outside-the-framework.md) | Django serves the web, and the logic lives outside it |
| [0013](0013-the-look-from-tabler-and-design-tokens.md) | the look comes from Tabler and one file of design tokens |
| [0014](0014-building-blocks-shipped-and-removed.md) | building blocks are shipped and tested, and removed when unused |
| [0015](0015-rules-for-agents-as-skills.md) | the rules for agents are skills, updated without touching a program's code |
| [0016](0016-a-job-that-waits-has-no-process.md) | a job that needs a person's approval waits without a process and runs again from its start |
| [0017](0017-access-data-of-users-in-a-vault.md) | what a user signs in with at another service is sealed and theirs alone, in a building block |
| [0018](0018-change-a-package-when-a-fix-around-it-is-not-enough.md) | a package is changed itself, if its license allows it, where a fix around it does not work, costs far more or is impossible |
| [0019](0019-correct-sqlite-multiwriter-with-one-patch.md) | sqlite-multiwriter is patched in six places: folded log files give back their disk space, no reader takes one for another, it works with SQLite 3.55.0, a small commit writes little, and a killed process or an opening at the wrong moment no longer makes a whole database look malformed |
| [0020](0020-three-variants-side-by-side.md) | Cove, Reef and Atoll live in one repository, side by side: shared once where that is easy, a file of its own per variant where not, and a register that lets no change forget one |
