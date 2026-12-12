# Moving the users' data into the converted program

How the data of the old program reaches the new one without loss (CNV-10): where it goes, how the import is built and
tested, how the result is verified, and how the switch happens with a way back. The rules are in
[rules-conversion.md](rules-conversion.md); tables, migrations and files in `aquarium-data`.

## 1. Where each kind of data goes

| The old program keeps | In Aquarium |
| --- | --- |
| its own information (records, lists, settings users made) | tables in `program.sqlite`, documents, or settings: the program's data on `/config` (DAT-01) |
| files users uploaded or the program produced | a folder on `/data` through the file gateway, or left in place as an external path |
| a database the user also uses elsewhere | left in place as working data through the block `external-db` (PostgreSQL, MariaDB, MySQL, a SQLite file); another system migrates |
| accounts and roles | Django's accounts and the program's roles; see §5 |
| logs and caches | not migrated; logs stay with the old deployment as long as the user wants them |

What goes where is part of the deviation report and the plan; the user approves it with `migration`.

## 2. The import

The migration is a function of the new program, not a one-off script: users of the old program who install the new
one need it too.

- **A catalog command** `import <object>` per kind of data, a job, reading the old data from a folder on `/data` or an
  upload through `transfer`; its use case reads through a port, so its tests use a fake source (`aquarium-backend`).
- **Repeatable:** running it twice changes nothing the second time; each imported record keeps the old key it is
  found by (the old ID, or a natural key the users know, such as an invoice number), and an existing one is updated
  or skipped, never doubled.
- **Observable:** it ends with a report of what was read, imported, updated, skipped and refused, each refusal with
  the record and the reason; a partial failure leaves a state that a second run completes.
- **Safe:** it runs with the protection of DAT-12 (the copies of the originals, the undo log) and after a backup; a
  dry run shows what it would do (UI-07).
- **Formats:** the old export or database is read as it is; the mapping of old fields to new ones is written once,
  in the adapter, with a test per rule (a renamed field, a split field, a unit changed, an empty value).

## 3. Building and testing it

1. **Copy first.** The old data and the old deployment's volumes are copied, and the copy is verified (sizes, counts,
   checksums) before anything else; the original is not touched again.
2. **Samples for the tests:** small synthetic or anonymized extracts in `tests/`, covering every case the mapping
   handles, also the broken ones the old data really contains (empty fields, wrong dates, duplicates).
3. **A rehearsal on a full copy,** in the development environment, never on the only copy (DAT-12); the import
   report and the checks of §4 are read with the user.
4. **Only then the real run,** at the switch (§6).

A copy of real data used for the rehearsal stays outside Git, on the development volumes, and is deleted after the
switch, with the user's yes.

## 4. Verifying

- **Counts** per kind of data: old against new, with every difference explained by the import report.
- **Sums and checksums:** amounts summed per account or period, files compared by SHA-256.
- **Samples:** a handful of records the user knows, looked at in the new interface together.
- **The characterization tests** still pass, and the cases recorded from the old program give the same results when
  run against the imported data.

The result goes into `records/conversion/` as a short migration record: the date, the counts, the differences and
their reasons.

## 5. Accounts

Names, e-mail addresses and roles move. Passwords move only as hashes the new program can check; otherwise every user
sets a new password at the first sign-in, and the user of the conversion decides which way. A password never passes
through the import in plain text, and a secret of the old program (an API key, a token) is never imported: it is set
up again as a Docker secret (SEC-05).

## 6. The switch and the way back

1. The new program runs on its own volumes next to the old one, with the rehearsed data, until the user is satisfied.
2. **At the switch:** the old program stops taking writes; the last copy is made and verified; the import runs; the
   checks of §4 pass; the new program takes over.
3. **The way back:** the old deployment is not removed and its data is not changed; until the user accepts the new
   program, going back means starting the old deployment with its data again.
4. The old deployment is removed only on the user's word (W1).

With the scope "single modules", each module's data switches with its module: from its switch on, only the new
program writes that data. With a trial scope the migration is planned and tested but runs only with the first real
version.

## 7. Documentation

`docs/installation.md` gets a section "Update from <old program>": what to copy, the import commands in order, the
checks, and the way back (CNV-10). The import commands appear in `docs/cli.md` like every command.
