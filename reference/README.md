# reference

The reference data the program ships, in `seed/`: the seeds as CSV files, and the shipped documents, such as the
components the page "About" lists. The schema comes from the Django migrations in
`src/app/platform/reference/migrations/`. The image build copies this folder to `/app/reference` and builds the
read-only reference database from it. See `docs/data.md`.
