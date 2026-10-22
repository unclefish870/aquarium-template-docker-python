# data

What the program's databases are made of: the SQL migrations of each database in `migrations/`, and the reference
data in `seed/`, as CSV files and TinyDB documents. The image build copies this folder to `/app/data` and builds the
reference database from it. See `docs/data.md`.
