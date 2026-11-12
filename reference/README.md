# reference

The reference data the program ships: the CSV seeds in `seed/`, and the shipped documents in `seed/reference.tinydb` once the
program has some. The schema comes from the Django migrations in `src/app/platform/reference/migrations/`. The
image build copies this folder to `/app/reference` and builds the read-only reference database from it. See
`docs/data.md`.
