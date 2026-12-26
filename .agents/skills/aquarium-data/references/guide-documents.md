# Guide: documents, reference data and mirrors

The three ways program information that is no ordinary table reaches the internal databases: documents,
shipped reference data, and mirrors of files that stay in Git. Not binding by itself; the rules are DAT-03, DAT-07,
DAT-09 and DAT-15 in `rules-persistence.md`. References in the template: `modules/dashboard/adapters/document_layouts.py`
(documents per account), `modules/system/adapters/document_tool_directory.py` (a record of the start),
`platform/reference/` with `reference/seed/media_type.csv` (reference data), `platform/system.py` (shipped documents),
`platform/shipped.py` (mirrors of the catalog and the texts).

## 1. When a document

A document fits when all of these hold; otherwise it is a table (`guide-tables.md`):

- one document per subject (an account, a tool, a start, a template), found by its ID;
- nested or without a fixed structure, read whole;
- read often, written seldom, and replaced whole when it changes;
- no query across documents beyond "all of this table" or one indexed field; no join, no sum, no counter.

Never in a document: a value of a setting, a counter, a list that grows with every action, anything another table
refers to, working data (DAT-01, DAT-07).

## 2. A document group of a module

1. **The place:** the group `<module>` in `/config/documents/`, its entry in `config/build/data_map.toml` (kind
   `config-file`, `kept` says what bounds it, `backup = true`), between the markers of the block if a block owns it.
2. **The adapter** `adapters/document_<thing>.py`:

```python
GROUP = "invoices"
TABLE = "designs"


def document_id(account: str) -> int:
    """56 bits of the SHA-256 of the account's name, from 1: no counter, the same ID in every try."""
    return int.from_bytes(hashlib.sha256(account.encode()).digest()[:7], "big") + 1


class DocumentDesigns:
    def __init__(self, folder: Path, write: Write) -> None:
        self._documents = Documents.of(group_file(folder, GROUP))   # the one reader of this file in this process
        self._write = write                                         # the one writer of the documents

    def design(self, account: str) -> Design:
        found = self._documents.get(TABLE, document_id(account))
        if not isinstance(found, Mapping) or found.get("account") != account:
            return Design.empty(account)                            # none, or another account's under the same ID
        return design_of(found)                                     # checked; a document it cannot read counts as none

    def keep(self, design: Design, version: int) -> Design:
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            change.put(TABLE, document_id(design.account), as_json(design, version + 1), version=version)
        return design.at(version + 1)
```

3. **The wiring** in `wiring.py`: `DocumentDesigns(parts.paths.documents, parts.write_documents)`. A document per
   account is also registered in `parts.account_documents` (an `AccountDocuments`), so that `export preference` and `import
   preference` carry it and deleting the account removes it.
4. **Tests:** a fake, the contract test against both, the conditional write that loses (`ChangedMeanwhileError`), a
   change sent twice that changes nothing more.

**What every change obeys** (DAT-07, `test_documents_writer.py`):

- It sets a whole document under its ID (`put`) or deletes it (`delete`); never `insert` (it counts an ID up), never
  `update` with a function, never `increment`. So a change sent again after the writer ended changes nothing more.
- The ID comes from what the document is about, never from a counter.
- A document several may change carries `version`; the change names the version it read, and the writer writes it
  only while the document still has it. The loser alone gets `ChangedMeanwhileError` (412 through the API).
- Table names that begin with `_` are the platform's.
- Only the platform opens a file of `documents/`; a module never reads or writes one itself
  (`platform/documents.py`, `platform/document_writer.py`).

**Reading:** `get(table, id)`, `all(table)`, `equal(table, field, value)`, `between(...)`, `ordered(table, field)`;
the last three keep an index per field. A reader sees a change at its next access (it compares inode, time and size).
What it returns is a copy the caller may change.

## 3. Reference data

Shipped facts the program never changes while it runs (DAT-03, DAT-09): units, currencies, rates, codes, mappings,
default lists. They replace every constant table in the code (DAT-15).

1. **Model** in `platform/reference/models.py`, with `db_table` equal to the seed's name, beside the template's
   own (`MediaType` and others), which stay.
2. **Migration** in `platform/reference/migrations/` (the schema).
3. **Seed** `reference/seed/<table>.csv`: header row with the column names, commas, UTF-8 with BOM, LF, quoted as RFC
   4180, sorted by the primary key (FMT-08). The image build creates `reference.sqlite` from it; the file is never
   committed.
4. **Read** through a port of the module and an adapter that queries the model; the router sends it to the read-only
   alias `reference`. A query that joins reference and program rows needs raw SQL with `ATTACH` (DAT-14); usually two
   queries are clearer.
5. **Change** the CSV file, or change the database directly in the dev container and write it back with
   `scripts/dev scripts/reference.py dump`; commit the CSV files. The dev container rebuilds the database when a seed
   is newer, and warns (`reference_kept`) instead when the database was changed since its last build.

Shipped **documents** (nested, read only) go into the one file of documents in `reference/seed/` and are read with
`Documents.of(paths.reference_documents, shipped=True)`; the license inventory of the build is the reference.

On update, the reference data is replaced whole; nothing the user created lives there. A list that starts shipped but
users then keep is no reference data: it is a table of the module, filled by a data migration (`guide-tables.md` §2).

## 4. Mirrors of shipped files

What is reviewed as a file in Git, but needed by the code as rows (to join, to refer to, to look up), stays a file and
is mirrored into a table at the start (DAT-15). The template mirrors the catalog (`command`, `command_argument`) and the
texts (`text`) this way. The pattern, in `platform/shipped.py`:

- a checksum of the file's content decides whether to load; nothing happens while it is unchanged;
- the load holds the migration lock and runs in one transaction, so that processes starting together never load twice
  and never see half of it;
- a row whose source left the file is kept with `current` off when other rows refer to it, otherwise removed;
- the code reads the rows from the database; the file stays the only place they are changed.

A module mirrors only what it really queries. A file the code only reads whole at the start (a definition, a
configuration) stays a file read by its loader (FMT-09).
