# ADR 0019: Correct sqlite-multiwriter with one patch

Status: accepted · Decided by: owner · Related: STK-08, DAT-11, QUA-01, REL-03, ADR 0005, ADR 0018

## Context

sqlite-multiwriter 0.7.0 has nine errors, most of which a program that runs for years meets. It keeps the commits of all
processes in a log of files of 16 MB, the segments, and folds them into the database once a second.

**Deleted segments stay in use.** The process that folds deletes the folded segments and lets go of them. Every other
process kept them open and mapped until it happened to fold itself or needed the slot for a later segment. A process
has 128 slots for each database, and a deleted file gives its disk space back only once no process has it open: up to
2 GB for each process and database stayed in use, unseen in any folder, until the program was restarted.

**A reader can get the bytes of another segment.** Segments whose numbers are 128 apart share a slot of a process. A
reader checks that the slot still holds its segment, and then that nobody is clearing it. Between these two checks,
another thread could clear the slot and fill it again, and the reader got the bytes of the other segment. The fold reads
the same way and would write them into the database. It takes a log of more than 128 segments (2 GB), as during a long
read with heavy writing, and a reader that pauses right there.

**With SQLite 3.55.0 it loses every commit.** SQLite hands each changed page to the extension with two calls: up to 3.54
a header and then the page, from 3.55.0 the page and then the header. The extension took the page for the last call and
looked in the header, which was not there yet, whether the transaction ends. Every commit reported success and wrote
nothing. Python 3.15.3 has the security fixes of the standard library and brings SQLite 3.55.0, and no version of the
extension supports it.

**A small commit writes hundreds of kilobytes.** A segment is filled with zeros before commits go into it, in writes of
1 MB. The page cache of Linux keeps such a write as one piece, on ext4 since Linux 6.16, and a commit that changes a few
pages of it makes the whole piece dirty. A commit of one row sent 300 KB to the disk on average, and a program that
nobody used wrote about 70 MB an hour. That wears out an SSD and keeps the disk of a NAS busy.

**A process killed at the wrong moment locks the database out.** The first process that opens a database creates the
first segment and then writes its header. When it is killed between the two, or the power fails before the header is on
the disk, a file without a header stays behind. From then on the extension refuses the database as malformed, although
nothing is wrong with it, and the program no longer starts. With Aquarium 1.4.0 this followed 28 of 4,765 kills of a
process that opens and closes a database again and again. On a busy disk the gap is wider.

**A process that opens a database while the last one closes it finds it malformed.** It looks at the size of the file
and then waits for the lock. Meanwhile the last process folds its log into the file, which grows. The one that waited
goes on with the old size, and with it every process that opens the database after it: each read fails as malformed
until all of them have closed the database.

**A process killed during a commit can stop all others.** The commits are found through an index in a file that all
processes share. A process that finds the lock of a dead one finishes its commit when the log holds all of it. The index
has room for 4 million entries, and a reader that stays open keeps the old ones in it. When it is so full that the rest
of the commit has no room, the extension marked the database as broken: every commit of every process ended with an I/O
error until all had closed the database. Nothing that was committed was lost.

**Two smaller errors in the C code.** The background thread and a fold that the program asks for used the same mark
without a lock, and empty lists were sorted through a null pointer. Neither had a visible effect with today's compilers.
The sanitizers of the compiler report both, and such reports hide the next real error.

## Decision

Aquarium changes the extension with one patch, `config/build/patches/sqlite-multiwriter-0.7.0.patch`:

1. The background thread that every process already has for each database looks at each of its rounds, once a second,
   which segments are gone, and lets go of them. The code that did this in the folding process moves into a function of
   its own, which both call.
2. A reader checks first that nobody is clearing the slot and then which segment it holds, so that a slot that was
   cleared between the two checks no longer passes.
3. The first page of a log shows which of the two calls SQLite makes first. The other one ends a page, and only when the
   first came right before it. The extension works with both orders.
4. The zeros of a segment are written in pieces of 16 KB.
5. A log that has only its first segment, and in it no header at all, is begun anew. This also opens a database that an
   older version left behind this way. A damaged header is refused as before, because commits can follow it.
6. The first process takes the size of the file once it holds the lock.
7. A commit of a dead process that has no room in the index stays pending. No other commit goes past it: the program gets
   `SQLITE_BUSY_SNAPSHOT`, which it answers by trying again. Whoever takes the lock next finishes it once there is room:
   the next commit, or the background thread within a second. The last process that closes the database finishes it as
   well, or leaves the log for the next start.
8. The mark of the next fold is atomic.
9. An empty list is not sorted.

The version is `0.7.0+patched.2`, and every start checks it together with the version of SQLite.

## Why

Code around the extension solves none of the nine reliably, one of the reasons of
[ADR 0018](0018-change-a-package-when-a-fix-around-it-is-not-enough.md).

A way around the first exists, but it is not reliable. A process that opens one more connection with a much shorter
`mw_compact_ms` takes the next fold, and lets go of its segments then. That needs something new to fold. On a quiet
database, every process would have to write into every database for it. While a read transaction stays open, such as
that of a backup, nothing newer can be folded, and the segments stay whatever the process does. The parameter is also
not documented. The change inside works in every case. It adds no thread, no timer and no setting, and a process that
lets go of a segment does exactly what the folding process does already: a segment in use stays until the next round,
and what was in a deleted one is in the database. Measured on one machine, the speed of writing is the same.

The others can only be changed inside: no code around the extension takes part in the checks of a reader, in the calls
of SQLite, in the filling of a segment or in what happens while a database is opened. For the second, a program that
reads two such segments from four threads got 30 wrong answers in 26.7 million changes of the slot, and none in 26.6
million with the change. With the fourth, the same commit sends 20 KB to the disk instead of 300. A program that nobody
uses writes less too, but by how much differs from start to start: between 22 and 66 MB an hour in four starts, instead
of 66 to 74. A commit takes as long as before.

SQLite also makes one of the two calls alone: when a page that is already in the log changes again in the same
transaction, or when a header gets a new checksum. A first form of the third change took any two calls for the same page
together. With SQLite 3.54, a change that was taken back with `ROLLBACK TO` could then be committed. So the extension
keeps the order it has seen and accepts only a pair in this order.

Pieces of 4 KB would send only 8 KB for each commit, but filling a segment then takes three times the processor time of
1 MB, and a process that opens a database alone fills a whole segment first. On a single core, a starting program
answered late in a third of the starts (51 of 144). With 16 KB it was 19 of 152, about as rarely as with 1 MB (4 of 48).

No commit can be in a segment without a header. The header is written before the first commit goes in, and a commit is
confirmed only after a sync of the same file. After 33,709 kills with the fifth and the sixth change, one process at a
time and up to four on one database, every database opened, with every confirmed row and an integrity check without a
finding.

## Rejected alternatives

- Make every process fold in turn, through a connection with a very short `mw_compact_ms`: not reliable, as above, and
  every process would pay for it with writes of its own.
- Smaller segments (`MW_SEG_MB`): the held space gets smaller, but it stays held, and their zeros are written in pieces
  of up to 1 MB all the same.
- Close and reopen the connections of every process from time to time: a transaction that runs keeps the database open,
  so it works only by chance, and every program pays for it.
- Wait for a new version of the extension: a program that runs for years would lose the disk space until then, and the
  security fixes of Python would wait with it.
- Build Python with the older SQLite: it would have to be built and tested for each architecture and every new version,
  and SQLite would stay behind for good.
- Leave the second error to the authors, because it is rare: a wrong page in a database does more harm than lost disk
  space, and nobody would notice it.

## Consequences

The stage `native` of the image applies the patch to the unchanged archive and stops when its lines do not match. The
release carries that archive, not a finished build: the image has always built the extension from its source for each
architecture. Each of the first six changes but the second has a test in Aquarium that fails without it. The error
behind the second shows itself only by chance, or with pauses built into the extension. The last three have tests of the
extension itself, which are part of the patch: `scripts/maintain/test_multiwriter` builds it and runs its whole test
suite, also with the sanitizers of the compiler, after every change of the patch and with every new version. All nine
are offered to the authors, the second one with the program that shows the error. Every new version of the extension is
checked for all of them: once a version has them, Aquarium builds that one unchanged. A new SQLite is never taken alone:
its changes are read for what the extension depends on, and the tests of the extension run against it first.
