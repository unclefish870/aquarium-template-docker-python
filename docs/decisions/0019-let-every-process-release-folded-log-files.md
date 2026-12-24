# ADR 0019: Let every process release folded log files

Status: accepted · Decided by: owner · Related: STK-08, DAT-11, REL-03, ADR 0005, ADR 0018

## Context

sqlite-multiwriter keeps the commits of all processes in a log of files of 16 MB, the segments, and folds them into the
database once a second. The process that folds deletes the folded segments and lets go of them. Every other process kept
them open and mapped until it happened to fold itself or needed the slot for a later segment. A process has 128 slots
for each database, and a deleted file gives its disk space back only once no process has it open: up to 2 GB for each
process and database stayed in use, unseen in any folder, until the program was restarted. Version 0.7.0 still behaves
this way.

The review of this change found a second error. Segments whose numbers are 128 apart share a slot of a process. A reader
checks that the slot still holds its segment, and then that nobody is clearing it. Between these two checks, another
thread could clear the slot and fill it again, and the reader got the bytes of the other segment. The fold reads the
same way and would write them into the database. It takes a log of more than 128 segments (2 GB), as during a long read
with heavy writing, and a reader that pauses right there.

## Decision

Aquarium changes the extension with one patch, `config/build/patches/sqlite-multiwriter-0.7.0.patch`. The background
thread that every process already has for each database looks at each of its rounds, once a second, which segments are
gone, and lets go of them. The code that did this in the folding process moves into a function of its own, which both
call. The same patch swaps the two checks of a reader, so that a slot that was cleared between them no longer passes.
The version is `0.7.0+patched.1`, and every start checks it.

## Why

A way around the extension exists, but it is not reliable, one of the three reasons of
[ADR 0018](0018-change-a-package-when-a-fix-around-it-is-not-enough.md). A process that opens one more connection with a
much shorter `mw_compact_ms` takes the next fold, and lets go of its segments then. That needs something new to fold.
On a quiet database, every process would have to write into every database for it. While a read transaction stays open,
such as that of a backup, nothing newer can be folded, and the segments stay whatever the process does. The parameter
is also not documented.

The change inside works in every case. It adds no thread, no timer and no setting, and a process that lets go of a
segment does exactly what the folding process does already: a segment in use stays until the next round, and what was in
a deleted one is in the database. Measured on one machine, the speed of writing is the same.

The order of the two checks can only be changed inside: no code around the extension takes part in them. A program that
reads two such segments from four threads got 30 wrong answers in 26.7 million changes of the slot, and none in 26.6
million with the change.

## Rejected alternatives

- Make every process fold in turn, through a connection with a very short `mw_compact_ms`: not reliable, as above, and
  every process would pay for it with writes of its own.
- Smaller segments (`MW_SEG_MB`): the held space gets smaller, but it stays held.
- Close and reopen the connections of every process from time to time: a transaction that runs keeps the database open,
  so it works only by chance, and every program pays for it.
- Wait for a new version of the extension: a program that runs for years would lose the disk space until then.
- Leave the second error to the authors, because it is rare: a wrong page in a database does more harm than lost disk
  space, and nobody would notice it.

## Consequences

The stage `native` of the image applies the patch to the unchanged archive and stops when its lines do not match. The
release carries that archive, not a finished build: the image has always built the extension from its source for each
architecture. A test with several processes fails without the first change. The second has no test here: the error shows
itself only by chance, or with pauses built into the extension. Both changes are offered to the authors, the second one
with the program that shows the error. Every new version of the extension is checked for both: once a version has them,
Aquarium builds that one unchanged.
