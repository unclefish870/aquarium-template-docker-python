# ADR 0006: The Glass Wall, and an ORM for each side

Status: accepted · Decided by: owner · Related: ARC-14, DAT-01, DAT-13

## Context

A program keeps data of two kinds: what it needs to run, small and its own, and what it works on, often large, the
user's, valuable without the program and read by other tools. The two need different guarantees.

## Decision

Every piece of data is internal or external, and the Glass Wall between them is never crossed. Internal data lives in
the Sanctum, on `/config` and in memory; external data passes only through the Aquarium Gateways: the file gateway
for files and folders, the relational database gateway for an external database. Each world of data has exactly one
tool: Django's ORM inside, SQLAlchemy with Alembic outside, fsspec for files. The line follows what the data is for,
not whose it is.

## Why

One tool per world gets each world's guarantees right once; a writer of its own makes its own mistakes, such as a
missing `fsync` or a followed symbolic link. Each side has the tool made for it, and the wall keeps either from
becoming the other.

## Rejected alternatives

- One ORM for both sides: the working data would be tied to the web framework, and the program's own database to the
  user's server.
- Internal data through a gateway too: the Sanctum's guarantees are not those of a user's database or share.
- Each module writes its files with `pathlib`: the guarantees would be as good as the weakest module.
- A direct path for one fast case: every guarantee of the gateway would have to be given there again.

## Consequences

There are two ORMs in one program, and no code crosses from one to the other; structural tests keep it so. A new
target comes only as an adapter behind its gateway, with that gateway's contract tests. The cleanup never touches
external data.
