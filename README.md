<h1 align="center">
  <img src=".github/readme/aquarium-banner.png" alt="Aquarium. We build the tank. You bring the fish." width="100%">
</h1>

<p align="center"><b>English</b> · <a href="README.de.md">Deutsch</a></p>

<p align="center">
  A full-stack GitHub template for self-hosted Python apps that run around the clock in Docker.<br>
  Your AI agent builds the program. Aquarium brings a tested core and the rules to build on it.
</p>

<p align="center">
  <a href="https://github.com/unclefish870/aquarium-template-docker-python/actions/workflows/ci.yml?query=event%3Apull_request"><img src="https://github.com/unclefish870/aquarium-template-docker-python/actions/workflows/ci.yml/badge.svg?event=pull_request" alt="CI"></a>
  <a href="https://github.com/unclefish870/aquarium-template-docker-python/releases/latest"><img src="https://img.shields.io/github/v/release/unclefish870/aquarium-template-docker-python?label=release&amp;color=8957e5" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-bf3989" alt="License: MIT"></a>
  <img src="https://img.shields.io/static/v1?label=docker&amp;message=linux/amd64%20%C2%B7%20linux/arm64&amp;color=2496ed" alt="Docker (linux/amd64, linux/arm64)">
  <br>
  <img src="https://img.shields.io/badge/python-3.15-3776ab" alt="Python 3.15">
  <img src="https://img.shields.io/badge/django-6.1-0c4b33" alt="Django 6.1">
  <img src="https://img.shields.io/badge/granian-2.8-ce422b" alt="Granian 2.8">
  <img src="https://img.shields.io/badge/vue-3.5-42b883" alt="Vue 3.5">
  <img src="https://img.shields.io/badge/tabler-1.8-066fd1" alt="Tabler 1.8">
</p>

<p align="center">
  <a href="#which-one-suits-you">Which one suits you?</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#what-you-get">What you get</a> ·
  <a href="#aquarium-core">Aquarium Core</a> ·
  <a href="#the-aquarium-cli">The CLI</a> ·
  <a href="#built-for-ai-agents">For AI agents</a> ·
  <a href="#tech-stack">Tech stack</a> ·
  <a href="#faq">FAQ</a>
</p>

> **New to building software with AI agents?** Aquarium brings the methods of professional software development to
> your project, so building with it can be a little more involved than you might expect. [Before you
> start](BEFORE_YOU_START.md) shows what that gives you and what to expect.

Aquarium is a starting point for programs that are meant to stay: a complete web app with a command line and an API,
running on your home server or NAS. It supplies the part underneath: processes that are supervised, data that is
backed up, caches and logs that stay within bounds, and a build you can repeat.

## Which one suits you?

Aquarium is a family of three variants, one for each size of program. All of them stand on Aquarium Core, follow the
same rules and keep the same security and quality. Your program is made from exactly one.

| Variant | Made for | How it runs | State |
| --- | --- | --- | --- |
| **[Aquarium Cove](#what-is-next)**, the light one | small programs, such as a notebook, a calendar or a tool for one task | one container, with fewer functions | in development |
| **[Aquarium Reef](variants/reef/README.md)**, the middle one | mid-sized programs with their own logic, jobs in the background and, if you want one, a database server beside them | one container with many processes that grow and shrink with the load | **ready to use** |
| **[Aquarium Atoll](#what-is-next)**, the large one | programs that need a GPU, a cache server of their own, several database servers or other specialists | several containers, asynchronous | planned |

**The template you get here today is Aquarium Reef.** Cove and Atoll cannot be used yet. Where the three will differ,
this page describes Reef.

With Reef, your program is one container, and other containers can run beside it, such as a database if you want one:
PostgreSQL, MariaDB or MySQL from `compose.database.yaml`, for working data in an external database. You can [change it
later](#change-the-database-keep-the-data) and keep your data. Services of other vendors can run beside it as well, such
as Gotenberg for PDF files or Ollama for a language model; the program calls them through their API ([companion
services](docs/architecture.md#companion-services)). An archive for invoices and receipts, a tool for a photo or media
collection, an inventory for your home or your network, a collector that fetches readings on a schedule and shows them
as charts: these are only examples, and there is room for many more ideas.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/aquarium-status-dark.png">
    <img src=".github/readme/aquarium-status-light.png" alt="The status page: cores, web workers, memory, the emergency mode, three running jobs with their progress and the volumes" width="100%">
  </picture>
</p>
<p align="center"><sub>The status page of the template as it ships, filled with example data.</sub></p>

## Why Aquarium?

Getting an app to run once is the easy part. Keeping it running for years on a home server is the part that takes
engineering.

AI agents write good code, but they cannot read minds. What nobody asks for does not get built. In a feature, you
notice that at once, the agent fixes it, and all is well. In the core of a container that runs around the clock you
notice it weeks later: temporary files pile up, memory keeps growing, files are orphaned, one fixed worker handles
everything, or the system throttles the container.

Aquarium takes care of that part once. It ships a tested core for exactly this kind of program, together with a rule
set that tells your agent how to build on it. Your time and your tokens go into your program, not into its plumbing.

> You could build this foundation yourself with your agent. The point is that you do not have to.

What a container that runs for years needs, and how Aquarium provides it:

| A long-running container needs | Aquarium brings | Read more |
| --- | --- | --- |
| a stack that stays the same from session to session | one tool per purpose with a rule of use, a list of blocked tools that names what to use instead, and fixed rules for adding what the stack does not cover | [Tech stack](#tech-stack) |
| processes that survive a crash or a hang | Aquarium Core supervises every process, ends one that hangs and sends its request again | [Aquarium Core](#aquarium-core) |
| data that does not grow without end | every internal store has a bound and a clean-up, and a test refuses a table without one | [docs/data.md](docs/data.md) |
| a fit to the machine it runs on | Aquarium Core fits web workers, jobs and caches to the cores and the memory, every second | [docs/operations.md](docs/operations.md#capacity-and-memory) |
| more than one way in | a web app, a CLI, an HTTP API and, if you want it, MCP for AI agents, all from one command catalog | [The Aquarium CLI](#the-aquarium-cli) |
| updates you can roll back | a backup before every update; a failed migration restores the data | [docs/installation.md](docs/installation.md#updates) |
| room to change your mind about the database | a backup of the external database restores into any of the four supported ones, with every value, key and counter | [Change the database, keep the data](#change-the-database-keep-the-data) |
| a build you can repeat | every file pinned with its checksum, new versions wait 5 days, the container never downloads anything | [docs/build.md](docs/build.md) |
| a way to know it still works | gates on every commit, every step and every milestone, down to mutation testing if you choose it | [Shown, not claimed](#shown-not-claimed) |

## What you get

Aquarium brings the frame that every such program needs. Your program is what you build inside it.

**Always there**

- **A web app** with a status page that shows the last 24 hours, jobs, schedules, backups, users and roles, settings,
  events, an audit log and measurements. Light and dark, a command palette on Ctrl+K, and English as standard:
  German comes along as an option, and you add any further language yourself.
- **The Aquarium CLI and its shell.** Every function of the program is a command, with `--json` and `--dry-run`.
- **An HTTP API** with an OpenAPI document, generated from the same commands.
- **Jobs and schedules.** One queue, each job in a process of its own, batch work that can stop and continue.
- **Backup and restore.** Signed archives, a check for every archive, a restore that does not need the program
  stopped, and a backup before every update. The external database is part of it.
- **Uploads and downloads.** Uploads come in pieces and resume after an interruption, downloads are streamed, and
  every list exports as CSV.
- **Users and sign-in.** Three fixed roles and roles of your own, and sign-in protection that slows attackers down
  instead of locking people out.
- **Notifications** to ntfy, Gotify, email, Telegram, Matrix and other services.
- **Calls to other services.** Your program calls their APIs through one way out, set up in the app with address and
  secret, and tells them through webhooks when something happened.
- **Logs with error IDs, an event table and `/metrics`** in the format Prometheus reads.

**Building blocks**

These are shipped and tested like the rest, and they are settled while planning: some your agent asks about, others
follow from what your program needs. One command removes a block the program does not use, with its code, tests,
packages and texts.

| Block | What it adds |
| --- | --- |
| `two-factor` | sign-in with a second factor from an authenticator app, with recovery codes |
| `backup-encryption` | backups encrypted with a password |
| `external-access` | other programs reach yours from outside: access tokens, OAuth clients, MCP for AI agents, an API reference |
| `external-db` | working data in an external database: PostgreSQL, MariaDB, MySQL or a SQLite file, with a way from each to every other |
| `installable-app` | the web app installs from the browser, with its own icon and window |
| `feedback` | a sound, a spoken message or a system notification when one of your jobs has ended |
| `dashboard` | a view whose tiles each user arranges and resizes |
| `sortable` | a list the user reorders by dragging or with the keyboard |
| `panes` | two resizable panes side by side |
| `user-secrets` | each user stores their own passwords and tokens for other services, sealed and used only for them |

**Supported out of the box**

| Through | Supported |
| --- | --- |
| The relational database gateway, for an external database | **PostgreSQL**, **MariaDB**, **MySQL** and a **SQLite** file on a local disk |
| The file gateway, for working files | **local folders**; mounted shares over **SMB/CIFS** or **NFS**, such as a NAS or a Windows share; folders on **WebDAV** servers, such as Nextcloud, ownCloud or a NAS; folders on **SFTP** servers |

This list is not a limit. A database or a kind of storage that is not on it can be added as an adapter behind its
gateway, by fixed rules and with the same contract tests.

<table>
  <tr>
    <td width="50%"><img src=".github/readme/aquarium-charts.png" alt="Charts of the last 24 hours: memory, jobs and requests"><br><sub>The last 24 hours: memory, jobs and requests</sub></td>
    <td width="50%"><img src=".github/readme/aquarium-jobs.png" alt="The list of jobs in the dark scheme, with the jobs of the last day drawn on their slots"><br><sub>Jobs, with the last day on its slots</sub></td>
  </tr>
  <tr>
    <td><img src=".github/readme/aquarium-palette.png" alt="The command palette in the dark scheme, searching for back and offering views and commands"><br><sub>The command palette on Ctrl+K</sub></td>
    <td><div align="center"><img src=".github/readme/aquarium-phone.png" alt="The status page on a phone" width="42%"></div><sub>The same app on a phone</sub></td>
  </tr>
</table>

<sub>All pictures show the template as it ships, in its default look, filled with example data.</sub>

### Change the database, keep the data

Which database a program uses is often settled on the first day and then stays for good, because moving the data is
too much work. With Aquarium you can decide again later. **A backup made on one of the four databases restores into
any of the others.**

Start with a SQLite file and no second container. Move to PostgreSQL when the program has grown. Go to MariaDB
because your NAS already runs one, or go back. The way is the same each time:

1. Make a backup.
2. Point the settings at the new, empty database and start the container again.
3. Restore the backup.

The restore builds the tables in the new database and fills them, and your program's code stays as it is. Every value,
every key and every counter comes back as it was. The old database is not touched, so the way back stays open. If the
restore fails, the new database goes back to the state it had before.

A backup for each database would have been the first mile. The rest of the way is in the details: each database has
its own idea of times, exact decimals, letter case and keys that point in a circle. So a backup holds the data in a form
that belongs to none of them, and the tests take it from each of the four into each of the four, on real servers, and
once around through all of them. The steps in full are in [docs/data.md](docs/data.md#moving-to-another-database).

## What is fixed and what is yours

Aquarium is a foundation, not a finished program. The pages it brings, such as status, jobs and backups, are the frame
around your program. What the program does, and how it looks, is up to you.

- **Your functions.** Each area of your program becomes a module with its own logic, its own data and its own
  screens. Every function you add is at the same time a command, an API endpoint and, if you want it, a tool for agents.
- **Your look.** The look the template ships is only a sample. Before the first screen is built there is a design
  phase: your agent shows you two or three directions, or follows an example you like or a finished design that you
  bring. Colors for light and dark, fonts, spacing, corners, shadows, motion and the icon all come from one file of
  design tokens. The components underneath stay the same, Tabler's on Bootstrap, and they can be shaped in many places.
  A workbench in the development build shows every design token and every component with a live example and its rule of
  use.
- **Your name.** After setup, your program carries its own name everywhere: in the web app, on the command line, in the
  API and on the image. The banner of the command line shows your program's name in the colors of your design, not
  Aquarium's. Aquarium itself appears only in small print, like the other packages your program is built from: with its
  variant and version in `--version` and on the About page, and with its license in `THIRD_PARTY_NOTICES.md`. The line
  `built with Aquarium` under the banner is yours to keep or remove.
- **Where the working data lives.** In files on a volume, a NAS share or a WebDAV or SFTP server, in an external
  database, or in both. Which of the four databases it is, you can change later.
- **More than the stack.** What the stack does not cover can be added: a library, a tool, a function nobody foresaw.
  The rules say how, not whether. Extensions are welcome.
- **Your call on the rules.** In your own project you can loosen a rule or test less, at your own risk. The agent
  records what you decided.

Fixed are the foundation underneath and one thing in the stack: for a purpose it covers there is one tool, and the
agent does not add a second one alongside it. That is what keeps a program maintainable over years and from one agent
session to the next.

## Is Aquarium for you?

| A good fit | Probably not the right template |
| --- | --- |
| a complete self-hosted app with its own logic and a web interface | a small command-line tool or a single script |
| a program that should run for years on a home server or a NAS | a small program for which all of this is too heavy |
| building with an AI agent | a program spread over several containers of its own, a cluster or work on a GPU |
| converting an existing program into something you can maintain | a program without a web interface: every Aquarium program has one |
| wanting the foundation decided, so that your attention goes into the program | wanting to pick each part of the stack yourself |

Some of the right column is on its way with [the other two variants](#which-one-suits-you): Aquarium Cove for small
programs, Aquarium Atoll for several containers and work on a GPU.

If you would rather choose your own stack, another template will serve you better, and that is perfectly fine.

## Quickstart

You need a Linux environment with Docker and Git: Linux itself, WSL2 on Windows, or a Linux VM on macOS. Everything
else lives in the image.

### Start your own project

**1. Create your repository.** Pick one of three ways. A plain `git clone` of this repository is not one of them:
your project gets its own history and no remote that points here.

- On GitHub, press **Use this template** at the top of this page.
- With the GitHub CLI:

  ```bash
  gh repo create my-program --private --clone \
    --template unclefish870/aquarium-template-docker-python
  ```

- Without GitHub, download the source of a release, unpack it and start a repository of your own:

  ```bash
  git init -b main
  git add .
  git commit -m "chore: start from Aquarium vX.Y.Z"
  ```

Converting a program you already have, in a repository with its history? Start the same way, for example from the
release archive: that copy is where the agent plans with you, and when you choose to keep your repository, it adds
Aquarium there and the history stays.

**2. Check your computer.**

```bash
scripts/doctor
```

It looks at Git, Docker with Compose and buildx, the kernel, the architecture, the memory, the clock and the free
space, and names the fix for anything that fails.

**3. Tell your agent what you want to build.** Open the folder in your AI tool and describe your program. The agent
reads [`AGENTS.md`](AGENTS.md), loads the Aquarium skills and starts with five short questions: your language, a new
program or a conversion, where it will run, the architecture, and your AI tools. Then it listens, asks what is still
open, writes a plan and waits for your approval. Only then does it build: first the setup step that turns the
template into your project, then one milestone after another.

On Windows with WSL, or with a Linux VM on a Mac, the agent can leave a signpost in a folder of your choice on Windows
or macOS, so that every AI tool you start there finds the project.

### Just want to look first?

The template is a complete program in itself. For a look, a plain clone is enough:

```bash
git clone https://github.com/unclefish870/aquarium-template-docker-python.git
cd aquarium-template-docker-python
scripts/update_toolchain fetch
docker compose up --build
```

The first build downloads and checks everything once and takes about 5 minutes. Later builds come from Docker's
cache. Then open `http://localhost:8080`. The setup page asks for a one-time code, which you find in the log as
`web_setup_code` (`docker compose logs app`).

<details>
<summary><b>Notes for each kind of computer</b></summary>

| Computer | What you need | Good to know |
| --- | --- | --- |
| Linux | Docker Engine with the Compose and buildx plugins, and Git | kernel 5.3 or later; your user needs permission to use Docker |
| Windows | WSL2 with a Linux distribution, Docker inside it or Docker Desktop, and Git in WSL | keep the project in the Linux file system of WSL, not on a Windows drive; WSL1 does not work |
| macOS | a Linux VM that runs Docker, for example Colima, Docker Desktop, OrbStack or Rancher Desktop | check the license of the product you pick; Apple Silicon is ARM64 |

The Docker engine needs at least 1 GiB of memory. Below that the program does not run stably. `scripts/doctor` also
warns when free space is short: it looks for about 10 GiB for the project and 30 GiB for Docker. Those are safety
margins and working room for building, for the cached build files, the development image and Docker's build cache.
They do not mean that your finished program will be that large.

Step by step, from a computer without Docker to a running program, with the options for macOS and their
licenses, is in [docs/installation.md](docs/installation.md).

I develop on Linux, on Windows with WSL2 and on macOS. If something does not work on your system, please tell me.

</details>

## Aquarium Core

Aquarium Core is the base every Aquarium program runs on, in every variant. It comes with the template as one package
under one name, built and tested for one kind of program: a container that runs around the clock. It does the work that
another stack hands to a process manager, a proxy in front of the workers and a cache server.

What it does for your program:

- It starts every process, watches it and brings it back when it ends or hangs.
- It makes sure a change is carried out exactly once, even if a process dies mid-request.
- It fits web workers, jobs and caches to the cores and the memory the container has at that moment.
- It lets every process write to the internal database at the same time.
- It keeps every internal table, folder, cache and log within a stated bound.

You do not run it, configure it or tune it. It works underneath, and your agent builds on it through fixed
interfaces.

You can still limit it as you would any other container. For a smaller share of the computer, Docker's own limits come
first, `cpus:` and `mem_limit:` in Compose: Aquarium Core measures them and fits everything to them. Two optional caps
in `.env` lower one number each, `WEB_MAX_WORKERS` for the web workers and `JOBS_MAX_PARALLEL` for the jobs at a time.
Within a limit it still adds and removes web workers and jobs with the load, from two web workers up to the limit,
instead of running at the limit when nothing asks for it ([docs/operations.md](docs/operations.md#capacity-and-memory)).

**Aquarium Halo** is its cache. Halo 1 sits in the memory of each process. Halo 2 is shared by the whole container
and lives in files on a tmpfs, where another stack would run a cache server. A cache here only ever holds copies:
every record goes to the database at once, and version counters in the database keep each copy current. Every cache
has a budget, so memory use stays within the limit of the container.

Want to see inside? [What is Aquarium Core?](AQUARIUM_CORE.md) opens it up: the parts, how they sit in the container,
how each one is tested and what the load test measures. That page goes into detail on purpose. Do not let it put you
off: a finished package is no less complex inside, you just rarely open it.

## The Aquarium CLI

Every Aquarium program has a complete command line. Whatever the web app can do, a command can do as well, which
makes the program easy to script and easy for an agent to operate.

<p align="center">
  <img src=".github/readme/aquarium-cli.png" alt="The Aquarium CLI in a terminal: the banner with the version, a backup, the lists of jobs and schedules, and a mistyped command with its hints" width="86%">
</p>
<p align="center"><sub>The template's own banner. In your program it shows your program's name.</sub></p>

A command that changes something first shows what it would do, and every command speaks JSON:

```text
$ docker compose exec app aquarium del schedule backup --dry-run
Dry run: nothing was changed.
The schedule backup would be deleted.
  daily at 03:00  backup  held

$ docker compose exec app aquarium type job 7 --json
Error: There is no job 7.
{
  "schema_version": 1,
  "error": {
    "message": "There is no job 7.",
    "exit_code": 5,
    "error_id": null,
    "argument": null
  }
}
```

- **A fixed set of verbs, each with one meaning.** `dir` lists, `type` shows one object, `new`, `edit`, `del` and
  `ren` do what they say, `cont` continues a job, `hold` pauses a schedule. There are 30 of them and no aliases.
  For functions your program adds, the rules keep further verbs in reserve, each with its own fixed meaning. This
  is the vocabulary of the Aquarium CLI: an agent reads the command reference once and knows it, and for people
  every command has `--help`.
- **Made for scripts.** Data goes to standard output, messages go to standard error, `--json` has a versioned
  schema, lists come in pages, and the exit codes are documented.
- **Careful with your data.** A command that deletes or overwrites asks first or needs `--yes`, and `--dry-run`
  shows exactly what would happen. There is no `--force`.
- **An interactive shell** with suggestions, highlighting and a menu on Tab.
- **Helpful when something is wrong.** When a command refuses, it names the cause and what to do about it, and an
  unexpected error carries an ID such as `E-3F9A` that leads to its record.

The part I like best is where the commands come from. A function of the program is one entry in the command catalog
and one use case. This is a whole entry, the one behind `type error`:

```python
TYPE_ERROR = Command(
    verb="type",
    object="error",
    arguments=(Argument("error-id", Kind.TEXT, positional=True, required=True),),
    examples=("type error E-3F9A", "type error e-3f9a --json"),
    result=ErrorDetails,
    exit_codes=(*_COMMON, ExitCode.INPUT),  # an error ID the table does not keep
    level=Level.OPERATE,
)
```

From these lines come the command `aquarium type error E-3F9A`, the endpoint `/api/v1/type/error`, the MCP tool
`type_error`, the help text and the level an account needs to run it. Every entry works the same way:

```mermaid
flowchart LR
    entry["one catalog entry and one use case"]
    entry --> cli["command of the Aquarium CLI and the shell"]
    entry --> api["endpoint of the HTTP API, with OpenAPI"]
    entry --> mcp["MCP tool for AI agents"]
    entry --> client["typed client of the web app"]
    entry --> reference["help texts and the command reference"]
    entry --> rest["schedules, roles and the audit log"]
```

So a command, its endpoint and its MCP tool can never drift apart, because they are the same thing. The steps for a
new function are in [docs/architecture.md](docs/architecture.md#a-new-function), every command is in
[docs/cli.md](docs/cli.md).

## Built for AI agents

The whole template is written so that an agent knows how to work here from its first message.

**How your agent works.** It starts with five questions, listens to what you want, and asks only what is still open,
at most three questions at a time. It writes down the requirements and a plan with milestones and acceptance
criteria, has the plan reviewed in a fresh context, and waits for your approval. Then it builds step by step: a test
first, one commit per step, green gates before it moves on. You choose how much it asks along the way: `autonomous`,
`guided` or `expert`.

**The rule set.** There are specific skills and rules for each area of Aquarium. Every rule has an ID, a reason, the
alternatives that were rejected and why, and when it applies. An agent that is tempted to do it differently can read why
not. It does not carry all of them at once: it loads the skills that belong to the phase and the topic at hand. The
entry is [`AGENTS.md`](AGENTS.md), the skills are in [`.agents/skills`](.agents/skills).

**Guardrails that make a wrong path fail.** Rules alone are only a hope. These checks make them hold:

| Guardrail | What it catches |
| --- | --- |
| import contracts in [`pyproject.toml`](pyproject.toml) | code that reaches across a layer or into another module |
| structural tests in [`tests/structure`](tests/structure) | a second way to the data, a table without a bound, a document that drifted from the code, a file without an owner |
| the list of blocked tools in [`config/build/blocked.toml`](config/build/blocked.toml) | a second tool for a purpose the stack already covers; the message names what to use instead |
| gates in five levels | `fast` before every commit, `check` after every step, `verify` at every milestone, `full` before a release, `mutation` to test the tests if you choose it |
| API tests from the OpenAPI document | an endpoint that answers differently than it is documented |

**Your tools.** Claude Code, Gemini CLI, Qwen Code, GitHub Copilot and Aider get a small pointer file; Claude Code,
GitHub Copilot and Cursor also get thin path hints (`aquarium-*`) that point to the area's skills. Codex, Antigravity,
Windsurf, Cline and every other tool that reads `AGENTS.md` and `.agents/skills/` need no extra pointer. A post-edit
hook (`scripts/agent_format.py`, wired for Claude Code, Antigravity and Gemini CLI) formats and lints each edited
Python, TypeScript, JavaScript, CSS or JSON file with ruff or Biome inside the dev container, and
`.claude/settings.json` keeps `.env` and `.secrets/` away from Claude's file tools. Some tools ask you to trust a
project folder before they apply its instructions, hooks and settings. If yours does, accept that prompt; details are in
[docs/development.md](docs/development.md#ai-tools-and-hooks). For planning, reviews and rule questions in pure chatbots
(Custom GPTs, ChatGPT projects, Gemini Gems, Claude projects, Perplexity projects), [`chat/`](chat/) ships a core
instruction and four generated knowledge files built from the same skills.

**Without an agent.** Aquarium is made for working with an agent, and that is where it is at its best. The scripts
work by hand as well: `scripts/setup` turns the template into your project and `scripts/prune` removes blocks. The
rules are long, though, and they were written to be read by agents.

**Agents as users of your program.** A program built on Aquarium explains itself to scripts and agents: a command
reference, `--help --json`, a short `/llms.txt`, the OpenAPI document and, with the `external-access` block, an MCP
server whose tools are the catalog's commands. Locally, an agent connects without a port and without a token, and it
starts with read access only. The details are in [docs/mcp.md](docs/mcp.md).

One honest note on cost. The rules are strict and the gates are thorough, so building here takes longer and uses
more tokens than building without them. That is on purpose: what gets built is a program that runs around the clock
for years, not one you start, use and close. The gates have fixed time budgets: 3 minutes before every commit, 4
minutes after a step, 10 minutes at the end of a milestone and 15 minutes before a release. They are measured on the
maintainers' machines; on yours it can take more or less time.

A few things are always tested: the gates before every commit, after every step and at every milestone, a test for
every acceptance criterion, written first, and the tests of Aquarium Core whenever Aquarium Core changes. How
much more is yours to choose, as one of four test packages. At the start, the agent asks you, names what each one finds
and what it costs, and recommends none; without an answer it takes `standard`, and you can change it at any time:

| Package | What it adds |
| --- | --- |
| `light` | the minimum: a test for every acceptance criterion and for every connection to the outside, a few generated inputs |
| `standard` | limits for untested code, automatic checks of your pages in a real browser, a short load test |
| `heavy` | mutation testing of the changed files, more generated inputs, a longer load test |
| `complete` | everything, as Aquarium tests itself |

The package is one line in `config/build/gates.toml`. More tests mean more safety, more time and more tokens; fewer
tests mean a faster build and more risk. While a step changes only your own part, its modules, commands, texts, pages
and new packages, the gates leave out the tests of Aquarium Core, with every package: those tests passed with the
template release. Only the browser checks of every page run again when your pages change. A changed version of a package
or a change to Aquarium Core itself brings them back, and the gate at the end of the milestone then takes about twice as
long. With GitHub, the agent also asks whether you want the GitHub CI at all; a private repository pays for it with its
free minutes. No project runs the template's hour of mutation testing over every file. The agent records what you
decided and never changes it on its own.

## The Aquarium Principles

Eight principles explain most of the choices you will find here. Each one is carried by rules and checked by tests,
which [docs/architecture.md](docs/architecture.md#the-aquarium-principles) lists.

| Principle | What follows from it |
| --- | --- |
| **The Glass Wall** | internal data inside, external data only through the gateways; the line follows what the data is for, not whose it is. That is why there are two ORMs, each made for its side |
| **One way** | one tool per purpose, never a second client, cache or writer alongside the first |
| **Build on what is there** | a new need extends the mechanism the program already has |
| **Proven before new** | where a finished package solves the problem, it is used; code of our own exists only where none fits, and it carries a name |
| **Nothing grows unchecked** | every internal store has a bound, and Aquarium Core fits the program to the machine |
| **Everything in the image** | nothing is installed or fetched while the container runs |
| **Data is not code** | facts live in the databases, and data the program reads never runs as code |
| **Shown, not claimed** | every promise rests on a test, a gate or a measurement |

## Tech stack

A proven core with a modern face. When I choose a tool, popularity alone is never the reason. What counts is what it
can do for a program that has to run for years: stability, reliability, how much of the machine it needs, and speed.
That leads to a mix of well-known parts, a few less common ones and some of Aquarium's own. Where a package had a
limit or a problem, I solved it with code of my own around the package and tested it, instead of changing the
package. A package marked Aquarium Edition is exactly that: the package as its authors publish it, with Aquarium's
code around it, tested together. Only where code around it is not enough do I change the package itself, if its
license allows it, and then the changed package comes with Aquarium's own release. So far that is one package,
sqlite-multiwriter, with [one small patch](docs/build.md#self-provided-packages).

The stack is where a program starts, not where it ends. For a purpose it does not cover, your agent adds a tool or
builds what is missing, by fixed rules: a finished package first, custom code where none fits, and a short record of the
choice.

**Inside the container**

| Purpose | Tool | Why this one |
| --- | --- | --- |
| The base | [Aquarium Core](AQUARIUM_CORE.md) | one package for what a container needs to run around the clock: it supervises the processes, carries out every change exactly once, fits the program to the machine and keeps its data within bounds |
| Web framework | [Django](https://github.com/django/django) | accounts, sessions and security middleware that are mature and well known; the business logic lives outside of it, in use cases |
| HTTP server | [Granian](https://github.com/emmett-framework/granian) | one small server per web worker, so that a single worker can be added, drained or renewed without touching the others |
| Static files | [WhiteNoise](https://github.com/evansd/whitenoise) | serves the built frontend with Brotli and gzip copies built into the image, so no separate web server is needed |
| Internal data | [SQLite](https://github.com/sqlite/sqlite) with multiple writers, through [sqlite-multiwriter](https://github.com/sqliteai/sqlite-multiwriter) (Aquarium Edition) | no second container to run, and every process writes at the same time |
| Documents | [TinyDB](https://github.com/msiemens/tinydb) (Aquarium Edition) | information without a fixed structure that is read all the time and changed rarely: it is stored in files on `/config`, every process keeps a cache of it in memory, and one writer of Aquarium Core writes it. Everything relational and everything written often stays in SQLite. Each has its purpose, and each purpose has one way |
| Caches | [Aquarium Halo](AQUARIUM_CORE.md#the-tank-and-its-parts), on [cachetools](https://github.com/tkem/cachetools) and [diskcache](https://github.com/grantjenks/python-diskcache) | files on a tmpfs do the work of a cache server |
| Background work | a job queue in [SQLite](https://github.com/sqlite/sqlite) (Aquarium Edition) | every job is a process of its own and survives a restart of the container |
| Cryptography | [cryptography](https://github.com/pyca/cryptography) | Ed25519 backup signatures, AES-256-GCM backup encryption and sealed secrets in the database |
| Command line | [the Aquarium CLI](#the-aquarium-cli), on [argparse](https://github.com/python/cpython/blob/main/Lib/argparse.py), [Rich](https://github.com/Textualize/rich) and [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) | generated from the command catalog |

**To the outside**

| Purpose | Tool | Why this one |
| --- | --- | --- |
| Working files | [the file gateway](docs/architecture.md#the-glass-wall), on [fsspec](https://github.com/fsspec/filesystem_spec) and [boltons](https://github.com/mahmoud/boltons) | one way to `/data`, to mounted folders and to folders on WebDAV and SFTP servers, with atomic writes |
| An external database | [the relational database gateway](docs/architecture.md#the-glass-wall), on [SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy), [Alembic](https://github.com/sqlalchemy/alembic), [psycopg](https://github.com/psycopg/psycopg) and [PyMySQL](https://github.com/PyMySQL/PyMySQL) | [PostgreSQL](https://github.com/postgres/postgres), [MariaDB](https://github.com/MariaDB/server), [MySQL](https://github.com/mysql/mysql-server) and a [SQLite](https://github.com/sqlite/sqlite) file, and a backup moves the data from each to every other; a database that is not on the list comes as an adapter behind the gateway |
| Calls to other services | [httpx2](https://github.com/pydantic/httpx2) | one way out, with time limits and checks of the address |
| Retries | [stamina](https://github.com/hynek/stamina) | bounded retries with backoff on gateways, notifications and external tools |
| Notifications | [Apprise](https://github.com/caronc/apprise) | one library for many services |
| AI agents | the official [MCP SDK](https://github.com/modelcontextprotocol/python-sdk) | the tools are generated, none is written by hand |
| Sign-in from outside | [django-oauth-toolkit](https://github.com/django-oauth/django-oauth-toolkit) | access tokens and OAuth clients on a maintained base |

**The interface**

| Purpose | Tool | Why this one |
| --- | --- | --- |
| The app | [Vue](https://github.com/vuejs/core) 3 with [TypeScript](https://github.com/microsoft/TypeScript), [Vue Router](https://github.com/vuejs/router), [Pinia](https://github.com/vuejs/pinia), [Pinia Colada](https://github.com/posva/pinia-colada) and [VueUse](https://github.com/vueuse/vueuse) | one app over the program's own API, every screen built the same way |
| The look | [Tabler](https://github.com/tabler/tabler) on [Bootstrap](https://github.com/twbs/bootstrap), through [Sass](https://github.com/sass/dart-sass), [design tokens](config/frontend/ui.json) and [Lucide](https://github.com/lucide-icons/lucide) icons | a clean, calm look made for application interfaces; the whole look changes in one file |
| Components | [BootstrapVueNext](https://github.com/bootstrap-vue-next/bootstrap-vue-next), [TanStack Table](https://github.com/TanStack/table) and [Virtual](https://github.com/TanStack/virtual) | focus handling, positioning and ARIA done once and tested by many |
| Forms, search and code | [Zod](https://github.com/colinhacks/zod), [Fuse.js](https://github.com/krisk/Fuse), [CodeMirror 6](https://code.haverbeke.berlin/codemirror/dev) and [tus](https://github.com/tus/tus-js-client) | generated form schemas, instant search in the command palette and combo boxes, code and diff views, and resumable uploads |
| Charts | [Apache ECharts](https://github.com/apache/echarts) | every chart of the app |
| Build | [Vite](https://github.com/vitejs/vite) | hashed files, built once into the image |

**Build and quality**

| Purpose | Tool | Why these |
| --- | --- | --- |
| Base image and packages | [Debian slim](https://github.com/debuerreotype/docker-debian-artifacts) pinned by [digest](https://github.com/opencontainers/image-spec/blob/main/descriptor.md#digests), [python-build-standalone](https://github.com/astral-sh/python-build-standalone), [uv](https://github.com/astral-sh/uv) and [npm](https://github.com/npm/cli) with lock files and checksums | the same build today and in a year |
| Tests | [pytest](https://github.com/pytest-dev/pytest), [Hypothesis](https://github.com/HypothesisWorks/hypothesis), [Schemathesis](https://github.com/schemathesis/schemathesis), [Vitest](https://github.com/vitest-dev/vitest) with [MSW](https://github.com/mswjs/msw) and [fast-check](https://github.com/dubzzz/fast-check), [Playwright](https://github.com/microsoft/playwright) with [axe-core](https://github.com/dequelabs/axe-core) | each kind of test has its tool: units, generated cases, the API from its own document, the interface in a real browser with accessibility checks |
| Checks | [ruff](https://github.com/astral-sh/ruff), [mypy](https://github.com/python/mypy) in strict mode, [import-linter](https://github.com/import-linter/import-linter), [deptry](https://github.com/osprey-oss/deptry), [vulture](https://github.com/jendrikseipp/vulture), [typos](https://github.com/crate-ci/typos), [Biome](https://github.com/biomejs/biome), [ESLint](https://github.com/eslint/eslint), [stylelint](https://github.com/stylelint/stylelint), [vue-tsc](https://github.com/vuejs/language-tools), [knip](https://github.com/webpro-nl/knip), [dependency-cruiser](https://github.com/sverweij/dependency-cruiser) | each checks what the others cannot: Python style, strict types, imports, unused code and spelling alongside TypeScript, Vue, styles, accessibility and dependency boundaries |
| Security and API | [gitleaks](https://github.com/gitleaks/gitleaks), [syft](https://github.com/anchore/syft), [pip-audit](https://github.com/pypa/pip-audit), [oasdiff](https://github.com/oasdiff/oasdiff), [actionlint](https://github.com/rhysd/actionlint) and [zizmor](https://github.com/zizmorcore/zizmor) | scans for leaked secrets, builds the SBOM, audits Python dependencies, guards the OpenAPI contract against breaking changes and checks GitHub workflows for errors and security issues |
| Mutation testing | [mutmut](https://github.com/boxed/mutmut) and [Stryker](https://github.com/stryker-mutator/stryker-js) | one for Python and one for TypeScript; they test the tests |

The full list with the rule of use for every tool is the purpose table in
[`rules-stack.md`](.agents/skills/aquarium-stack/references/rules-stack.md). Every component that ships, with its
license, is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Everything in the image

The image contains everything the program needs, and the build installs only what the repository pins: Python and npm
packages through their lock files, Debian packages from a fixed point in time, Python and the tools with their
checksums. A new version has to be at least 5 days old before a build may take it, because most compromised releases
are found within that time. A security fix never waits: it is taken at once, for that one package. Only one stage of
the build, `fetch`, has network access. Every later stage builds without it, and the running container never
downloads anything.

The reasons, the costs and the alternatives that were weighed are in [docs/build.md](docs/build.md).

## Security at a glance

- The container runs as a user without root rights, with a read-only file system and without any capabilities.
- Secrets come as Docker secrets and never end up in the image, in Git or in a log.
- Every backup is signed, so that a changed archive is noticed. Encryption is a building block.
- Passwords are hashed with scrypt, and a second factor is a building block.
- The port is published on `127.0.0.1` only. For HTTPS you put your own reverse proxy in front.
- [docs/security.md](docs/security.md) is the threat model: for every kind of input the danger, the countermeasure,
  the place in the code and the test that proves it. Its last section lists the known limits.

Security remains your own responsibility. Aquarium builds on proven packages such as Django for sign-in and
`cryptography` for signatures and encryption, and depends on their security just as you do. I build and maintain
Aquarium to the best of my knowledge and ability, but I cannot take responsibility for your program: you have to
assess your own project and decide which security measures it needs.

## Shown, not claimed

A README can say anything. This is what stands behind the sentences above:

| What | How it is checked |
| --- | --- |
| Layers and boundaries | 9 import contracts and the structural tests, on every commit |
| The tests themselves | mutation testing: at least 80% of the changes it makes to the code must be noticed by a test |
| Load and memory | a load test (from the package `standard` up) and the memory emergency mode run against the image in the verify and full gates |
| The API | every operation of the OpenAPI document is called with generated valid and invalid input |
| The interface | browser tests with accessibility checks, contrast measured in both color schemes, a visual comparison |
| Supply chain | audits of the Python and npm packages, a license audit, a secret scan over the whole history |
| Coverage | at least 90% of the kernel and of the domain and application layers |
| Behavior | more than 3,000 test functions in Python and more than 500 test cases in TypeScript, from unit tests to end-to-end runs against the image as it ships |

The template proves all of this for Aquarium Core with every release; for your own code you choose how much of it
runs. The gates run on x86-64 and on ARM64. What each level runs is described in
[docs/development.md](docs/development.md#the-gates).

**Where to check a claim.**

| Claim | Where to look |
| --- | --- |
| every protection has a test | [docs/security.md](docs/security.md) |
| a request survives the end of its worker and changes nothing twice | [`steward.py`](src/app/entrypoints/web/steward.py), [`once.py`](src/app/platform/once.py) and their tests |
| a backup moves between all four databases and every value comes back | [`test_external_backup_contract.py`](tests/contract/test_external_backup_contract.py) |
| nothing internal grows without a bound | [`data_map.toml`](config/build/data_map.toml), [`test_internal_stores.py`](tests/structure/test_internal_stores.py) |
| the layers hold | the import contracts in [`pyproject.toml`](pyproject.toml), [`tests/structure`](tests/structure) |
| the figures of the load test | [`load_test.py`](scripts/load_test.py), [docs/operations.md](docs/operations.md#load-test) |
| the build is pinned | [`targets.toml`](config/build/targets.toml), [`Dockerfile`](Dockerfile), [docs/build.md](docs/build.md) |

**Choices that may look unusual.** Each one is explained in the rule that carries it, together with the alternatives
that were rejected:

| Choice | Where it is explained |
| --- | --- |
| SQLite with several writers instead of a database server | DAT-11 in [`rules-persistence.md`](.agents/skills/aquarium-data/references/rules-persistence.md), [docs/data.md](docs/data.md) |
| a custom supervisor instead of a process manager | CTR-15 in [`rules-processes.md`](.agents/skills/aquarium-operations/references/rules-processes.md) |
| caches without a cache server | DAT-18 in [`rules-persistence.md`](.agents/skills/aquarium-data/references/rules-persistence.md) |
| polling instead of live connections | UI-02 in [`rules-server.md`](.agents/skills/aquarium-backend/references/rules-server.md) |
| one tool per purpose, with no exception on request | STK-01 and STK-05 in [`rules-stack.md`](.agents/skills/aquarium-stack/references/rules-stack.md) |

Known limits are listed under [Fair doubts, honest answers](#fair-doubts-honest-answers), in
[docs/security.md](docs/security.md#known-limits) and in [docs/build.md](docs/build.md#what-it-costs).

Programs have already been built on Aquarium, and beyond the gates I have tested it in real 24/7 operation over a
long period.

Even so, I cannot test everything, and I cannot know what you will build. If something does not run as it should,
Aquarium gives your agent what it needs to find the cause and fix it properly, and I would like to hear about it. See
[If something goes wrong](#if-something-goes-wrong).

There are costs, and you should know them. The first build needs the internet and some disk space, new package
versions arrive 5 days late, and the strict rules cost time and tokens in every build. How much of that you take on
is your decision, as described under [Built for AI agents](#built-for-ai-agents).

## If something goes wrong

**What your agent has to work with.** A program built on Aquarium keeps track of itself, so an agent does not have to
guess:

- Every unexpected error gets an ID such as `E-3F9A`, and `type error E-3F9A` shows its full record with the
  traceback.
- `dir event` lists the warnings and errors, `dir job` and `type job` show what a job did and where it failed, and
  `dir audit` shows who changed what.
- `status` and `/metrics` show what the program is doing right now and how the last 24 hours went.
- The rules include a method for debugging: first a command that reproduces the fault, then the proven cause, then a
  test, then the fix.

Your agent reads all of this from the running program, through the command line or, with the
`external-access` block, through MCP. The known problems with what helps, from the build to the connections, and the
limits of the program are in [docs/troubleshooting.md](docs/troubleshooting.md).

**Please tell me.** If you find a bug, or you just notice something that looks wrong, please
[open an issue](https://github.com/unclefish870/aquarium-template-docker-python/issues/new/choose). An observation is
welcome too; it does not have to be a finished bug report. The form asks for what helps most:

- the version line of `aquarium --version`,
- the output of `scripts/doctor`,
- what you did, what you expected and what happened instead,
- the record of the error (`type error <ID>`), if there is one.

Secret values are masked before the program stores anything. Still, read what you paste into a public issue.

**A security vulnerability** goes privately, never into a public issue: [SECURITY.md](SECURITY.md) describes the
way.

Your agent can put a report together for you. When a program is finished, it also shows you what it noted about the
rules themselves along the way and asks whether it may send that as feedback. Nothing is sent without your consent.

## Working with it

<details>
<summary><b>Daily use: the commands</b></summary>

All scripts start on the host. What needs Python, uv or npm runs in the dev container, which the scripts start
themselves.

| Purpose | Command |
| --- | --- |
| Check this computer | `scripts/doctor` |
| A shell or a command in the dev container | `scripts/dev`, `scripts/dev <command>` |
| The interface with hot reload | `scripts/dev scripts/vue.py dev` |
| Gates before a commit, after a step, at a milestone, before a release | `scripts/gates fast`, `scripts/gates check`, `scripts/gates verify`, `scripts/gates full` (each with `--package light\|standard\|heavy\|complete` for one run) |
| Mutation testing | `scripts/gates mutation` |
| The setup step | `scripts/setup check`, `scripts/setup apply` |
| Remove or restore building blocks | `scripts/prune <block>`, `scripts/prune --restore <block>` |
| Licenses and notices | `scripts/licenses generate`, `scripts/licenses audit` |
| The final checks of a project | `scripts/finish check` |
| Convert an existing repository | `scripts/convert prepare`, `scripts/convert check` |
| Run the program | `docker compose up --build` |
| A command in the running program | `docker compose exec app aquarium <command>` |

</details>

<details>
<summary><b>File map: what is where</b></summary>

| Path | What it holds |
| --- | --- |
| `AGENTS.md` | the entry point for every AI agent |
| `CLAUDE.md`, `GEMINI.md`, `QWEN.md`, `.aider.conf.yml`, `.github/copilot-instructions.md` | pointer files that lead each tool to `AGENTS.md` |
| `.agents/skills/`, `.agents/hooks.json` | the Aquarium skills (rules and guides) and the post-edit hook for Antigravity |
| `.claude/`, `.github/instructions/`, `.cursor/rules/`, `.gemini/` | Claude Code pointer skills and settings, plus `aquarium-*` path hints and hooks per tool |
| `chat/` | the chat package for pure chatbots: core instruction, setup guide and four generated knowledge files |
| `src/app/` | the program: kernel, platform, modules, command catalog, entry points |
| `frontend/` | the Vue app |
| `config/` | behavior (`backend/`), the build (`build/`), look and texts (`frontend/`), the settings users change (`settings/`) |
| `docs/` | the documentation of the program |
| `docs/reference/` | an offline reference of the interface parts, for agents; it is documentation |
| `reference/` | the reference data the program ships, as CSV seeds; it is data |
| `tests/` | the tests by kind: `unit`, `integration`, `contract`, `structure`, `browser`, `e2e` |
| `scripts/` | the commands of the table above |
| `toolchain/` | a local cache for the few build files that have no dependable source; Git ignores it |
| `Dockerfile`, `compose.yaml`, `compose.dev.yaml`, `compose.database.yaml`, `.env.example` | the image, the program as it runs, the dev container, a PostgreSQL, MariaDB or MySQL container for the `external-db` block, the values for your machine |
| `pyproject.toml`, `uv.lock` | the project, its Python packages and the configuration of the tools |
| `.devcontainer/` | the dev container for editors |
| `biome.json`, `.pre-commit-config.yaml`, `.gitattributes`, `.gitignore`, `.dockerignore` | the settings of the checks, the hooks, Git and Docker |
| `LICENSE`, `THIRD_PARTY_NOTICES.md` | the license, and every component that ships with its license |

</details>

<details>
<summary><b>Updating</b></summary>

- **A package:** `scripts/dev uv lock --upgrade-package <name>` for Python, and in the dev container
  `npm install --save-exact <name>@<version>` in `frontend/` for the interface. Both take only versions that are at
  least 5 days old.
- **Python, the tools and the Debian snapshot:** `scripts/update_toolchain update`, then `scripts/gates verify`.
- **Aquarium itself:** `scripts/update_standards check` shows a newer version of the rules, and
  `scripts/update_standards apply` takes it. It replaces only the files that belong to the template and never touches
  your code. That works because the template's files are a fixed list: the skills, the pointer files of your AI tools,
  the marked blocks of `AGENTS.md` and the chat package in `chat/`. The update verifies the checksums of the skills and
  replaces nothing else. Fixes and changes to the code of the foundation come with every release that has them, a
  small one too, as steps for existing projects, security fixes first, and your agent carries them out in your project
  as a step of its own. So a project that already exists keeps getting fixes and improvements, and you decide when.
- **A running program:** start the new image on the same volumes. The program first backs up, then migrates. If
  a migration fails, it restores the data and says so.

More in [docs/build.md](docs/build.md#keeping-packages-and-tools-current) and
[docs/installation.md](docs/installation.md#updates).

</details>

<details>
<summary><b>Troubleshooting the first start</b></summary>

Every refusal of the program names what is wrong and what to do. These are the ones you are most likely to meet at
the beginning. The full table is in [docs/troubleshooting.md](docs/troubleshooting.md).

| What you see | Why | What to do |
| --- | --- | --- |
| `scripts/doctor` stops at WSL1 or at Windows without WSL | Docker needs a Linux kernel | install WSL2, as the message describes |
| `kernel_too_old` | the kernel is older than 5.3, which Aquarium Core needs | update the operating system of the host |
| `shm_too_small` | the container has Docker's default of 64 MiB shared memory | start it as `compose.yaml` does, with `shm_size: 1g` |
| `cache_not_tmpfs` | `/run/aquarium` is not a tmpfs | mount it as `compose.yaml` does |
| `config_volume_network`, `config_volume_fuse` | `/config` is on a network share or a FUSE file system, where the databases would get damaged | put `/config` on a local disk; on Unraid under `/mnt/cache/appdata/` |
| `data_volume_not_mounted` | `/data` is missing | mount it; the program does not fall back to writing inside the container |
| `config_volume_not_writable`, `data_volume_not_writable` | the user of the container may not write the folder | make that user the folder's owner, or start with `--user` set to its owner |
| the setup page asks for a code | no user exists yet | the code is the event `web_setup_code` in the log of the container |
| `request_rejected` with `reason=host` | you opened the program by a name it does not know | add the name to `web.allowed_hosts` |

</details>

Where your program will run is one of the first questions your agent asks: Unraid, TrueNAS SCALE, Synology, Portainer,
CasaOS, plain Docker Compose or a server in the cloud. The template ships no ready-made files for these systems. Your
agent writes them for your program in the setup step, by fixed rules, and
[docs/installation.md](docs/installation.md#running-on-another-system) names the values each system needs.

## Fair doubts, honest answers

**"It has one maintainer."** So far I have built Aquarium alone. A second maintainer is about to join, and later I
want to open the project for contributors. Either way, the load-bearing parts have names, tests and
documentation instead of living in one head. And a project built from the template is your own copy with all of its
code. It does not depend on me or on any service of mine while it runs.

**"It brings infrastructure of its own."** It does, in one place and under one name: Aquarium Core, built where no
finished package did the job. The reason for the effort is stability. This is a foundation for a program that runs
around the clock for years, not for one you start, use and close. Everything else is a finished package, used by its
rule of use. Aquarium Core is opened up in [What is Aquarium Core?](AQUARIUM_CORE.md) and documented in
[docs/architecture.md](docs/architecture.md), and each of its parts has tests of its own.

**"An agent will not understand these abstractions."** Agents do not have to guess. The parts have fixed names, the
rules say which one to use for what, and a wrong path fails a test instead of slipping through.

**"What happens when Django or Vue release a new major version?"** The versions are pinned, updates run through the
gates, and a change that needs work in existing projects comes as a major version of Aquarium with migration notes.
You decide if and when you take it. Fixes and improvements to Aquarium itself reach a project that already exists
with every version, security fixes first: see Updating under [Working with it](#working-with-it).

**"That is a lot of rules."** It is, and you do not have to read them. Your agent does. For you there are this page
and the documents in [`docs/`](docs).

**Limits you should know.** Aquarium programs compute on the CPU only, and one container works with the data of one
installation at a time, so there is no scaling across several machines. It runs on a server in the cloud as well as at
home, but always as that one container: a lock refuses a second one on the same data, so it does not go behind a load
balancer as several copies ([docs/installation.md](docs/installation.md#a-server-in-the-cloud)). For that, Aquarium
Atoll is planned. The internal data needs a local disk.
The external databases it supports are PostgreSQL, MariaDB, MySQL and a SQLite file; another one needs an adapter first.

## FAQ

The questions readers ask are answered in [docs/faq.md](docs/faq.md), each briefly and with a link to the detail:
why Django and Granian and not FastAPI, why Tabler, why SQLite inside and why sqlite-multiwriter, why no Redis,
no Celery and no WebSockets, whether it runs on Windows or macOS, how to convert a program you already have, and
more.

## About the name

The name goes back to a nickname from the zodiac sign Pisces, and it fits the idea. A Docker app is a bit like an
aquarium: a fixed tank that you arrange inside as you like, with the fish you choose. But the tank has to do its job
first: stay watertight, keep the pump running, keep the water moving and the temperature stable. That is the part
Aquarium hands you finished. What lives in it is yours.

Aquarium comes from a working developer who has been running it around the clock for a long time.

## What is next

The other two variants of [the family](#which-one-suits-you):

- **Aquarium Cove** is in development. It will be the light one, for small programs: fewer functions, and the same
  security and quality.
- **Aquarium Atoll** is planned. It will be the large, asynchronous one, with several containers and room for more load
  and for things like a GPU.

Neither can be used yet, so nothing on this page depends on them.

## Documentation

Every document with one sentence, in the order to read them, is in [docs/README.md](docs/README.md).

| Document | What it covers |
| --- | --- |
| [AQUARIUM_CORE.md](AQUARIUM_CORE.md) | what Aquarium Core is: its parts, how they sit in the container and how each one is tested |
| [docs/why.md](docs/why.md) | why Aquarium exists, the ideas it is built on, and the objections to its stack with their answers |
| [docs/terms.md](docs/terms.md) | every name Aquarium gives a thing, with its exact meaning |
| [docs/decisions/](docs/decisions/README.md) | the decisions that shaped Aquarium, each with the ways that were rejected |
| [docs/faq.md](docs/faq.md) | the questions readers ask, each with a short answer |
| [docs/architecture.md](docs/architecture.md) | layers, modules, processes, the Glass Wall, building blocks, how to add a function |
| [docs/installation.md](docs/installation.md) | from nothing to a running program, volumes, updates and the way back, other systems, the reverse proxy |
| [docs/operations.md](docs/operations.md) | logs, jobs, status, capacity, emergency modes, the web interface |
| [docs/troubleshooting.md](docs/troubleshooting.md) | every known problem with what helps, and the limits |
| [docs/data.md](docs/data.md) | where every piece of data lives and how long it is kept |
| [docs/backup.md](docs/backup.md) | backup, verify, restore, signature and encryption |
| [docs/configuration.md](docs/configuration.md) | files, settings, secrets, notifications |
| [docs/security.md](docs/security.md) | the threat model with the test for every protection |
| [docs/development.md](docs/development.md) | the dev container, the gates and the tests |
| [docs/build.md](docs/build.md) | the image and the toolchain |
| [docs/cli.md](docs/cli.md), [docs/api.md](docs/api.md), [docs/mcp.md](docs/mcp.md) | the three ways in for people, scripts and agents |
| [SECURITY.md](SECURITY.md) | how to report a vulnerability privately |

## License and thanks

Aquarium is released under the [MIT license](LICENSE). Programs you build with it are yours, under the license you
choose.

Aquarium stands on the work of many open-source projects, each listed with its license in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Thank you to everyone who builds, maintains and supports open source.
Without your work, Aquarium would not exist.

To start, press **Use this template** and tell your agent what you want to build. If Aquarium saves you time, a star
helps other people find it. And if something does not work, an issue helps me fix it.
