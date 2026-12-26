# Aquarium Reef

**English** · [Deutsch](README.de.md)

The middle one of the [Aquarium family](../../README.md#which-one-suits-you), and the one you can use today. It is made
for mid-sized programs: a complete web app with its own logic, with work in the background and, if you want one, a
database server beside it.

What every variant of Aquarium brings, from Aquarium Core to the rules for your agent, is in the
[README of the family](../../README.md). This page only says what makes Reef what it is.

## What makes it Reef

| What | How Reef does it | Read more |
| --- | --- | --- |
| **One container, many processes** | from two web workers up to one per core, and every job in a process of its own; their number follows the load and the memory the container has at that moment | [docs/operations.md](../../docs/operations.md#capacity-and-memory) |
| **Many writers at once** | every process writes to the internal databases at the same time, through sqlite-multiwriter; no database server is needed for that | [docs/data.md](../../docs/data.md) |
| **Documents with one writer** | information without a fixed structure lies in TinyDB, every process reads it from its own memory, and the Scribe writes it for all of them | [docs/architecture.md](../../docs/architecture.md#processes) |
| **A cache the processes share** | Aquarium Halo has both of its levels: Halo 1 in every process, Halo 2 for the whole container on a tmpfs | [AQUARIUM_CORE.md](../../AQUARIUM_CORE.md#the-tank-and-its-parts) |
| **External databases** | PostgreSQL, MariaDB, MySQL or a SQLite file for the working data, and a backup takes the data from each of them to every other | [Change the database, keep the data](../../README.md#change-the-database-keep-the-data) |
| **Access from outside** | access tokens, OAuth clients, MCP for AI agents and an API reference, as a building block | [docs/api.md](../../docs/api.md) |
| **An upper limit of your own** | `WEB_MAX_WORKERS` in `.env` caps the web workers when Reef should take less of the machine | [docs/configuration.md](../../docs/configuration.md) |

## When another one will suit you better

- **Aquarium Cove**, when your program is small. It is in development.
- **Aquarium Atoll**, when the work needs a GPU or several containers of your own. It is planned.

Neither can be used yet. [What is next](../../README.md#what-is-next) says what they will be.

## Start with it

There is nothing to choose today: the template is Reef. The [quickstart](../../README.md#quickstart) leads you from the
button **Use this template** to the first conversation with your agent. In your project this folder is gone, its files
lie at their place among the others, and the page "About" of your program names the variant.

If you develop Aquarium itself: what lies in this folder, and how the variants share the rest, is in
[docs/development.md](../../docs/development.md#variants).
