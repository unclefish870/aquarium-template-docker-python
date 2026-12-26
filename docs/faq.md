# FAQ

## Overview

The questions readers ask before and while they use Aquarium, grouped by topic. Each answer is short and links to the
document that holds the detail. What Aquarium is and how to start are in the [README](../README.md) of the repository;
common problems and their fixes are in [troubleshooting.md](troubleshooting.md).

## Before you start
<!-- aquarium:begin template -->

### What kind of program is Aquarium made for?

A complete self-hosted program with its own logic and a web interface, meant to run for years on a home server or a NAS
and built with an AI agent. Aquarium is a family with a variant for each size of program. The one you can use today is
Aquarium Reef, for mid-sized programs. Aquarium Cove, for small programs, is in development; Aquarium Atoll, for several
containers and work on a GPU, is planned. Which one suits you is in the
[README](../README.md#which-one-suits-you). A small command-line tool or a cluster is not what Aquarium is for.

### Can I look around before I start a project of my own?

Yes. The template is a complete program in itself, and a plain clone is enough to build and start it
([installation.md](installation.md#from-nothing-to-a-running-program)). A project of your own starts from the
template as the README's quickstart shows.
<!-- aquarium:end template -->

### What does my computer need?

Docker with Compose and buildx, and Git; everything else is in the image. `scripts/doctor` checks a computer and names
the fix for anything missing or too small ([installation.md](installation.md#checking-a-computer)).

### Does it run on Windows or macOS?

Aquarium builds Linux containers. On Windows, that means WSL2, on macOS a Linux VM that runs Docker
([installation.md](installation.md#the-linux-environment-per-computer)).

### Does the program need the internet while it runs?

No. The container never downloads anything, at startup or while it runs; the build loads everything once
([build.md](build.md#why-the-image-brings-everything)). It reaches out only where you set that up yourself, for
example for notifications or for a service your program calls.
<!-- aquarium:begin template -->

### Can I convert a program I already have?

Yes. The agent first checks that the program can be a Python program in a Linux container, then records what it does
today, lets you decide what stays, and rebuilds it step by step. A program in another language is rebuilt in Python
from its behavior. `scripts/convert` assists with it
([build.md](build.md#scripts-for-setup-building-blocks-licenses-and-closing)).
<!-- aquarium:end template -->

### Which languages can my program speak?

English always, as standard. German comes along as an option, for the interface and for the documents; you choose it
in planning. Any further language you add yourself: name it in planning, and the setup step wires it the way German is
wired and copies the English texts, which your agent translates in the first milestone. The documents can be in
English, in English with further languages, or in one other language. Aquarium's own documentation is in English.

## Working with an agent

### Which AI tools work with it?

Every tool that reads `AGENTS.md`, the entry for every agent. Claude Code, Gemini CLI, Qwen Code, GitHub Copilot and
Aider get a small pointer file to it, and Claude Code, GitHub Copilot and Cursor also get thin path hints to the skills;
Codex, Antigravity, Windsurf, Cline and others need nothing extra. Some tools ask you to trust a project folder before
they apply its instructions; accept that prompt.

### Do I have to read the rules?

No. The rules are written for the agent, which loads the skills that belong to the phase and the topic at hand. For
you, there are the README and the documents in this folder ([README.md](README.md)).

### Can I work without an agent?

Aquarium is made for working with an agent. The scripts work by hand as well: `scripts/setup` turns the template into
your project and `scripts/prune` removes building blocks
([build.md](build.md#scripts-for-setup-building-blocks-licenses-and-closing)). The rules are long, though, and written
to be read by agents.

### Can I swap a part of the stack?

For a purpose the stack covers, no. The agent will decline and tell you openly that Aquarium may then not be the
right template. For anything the stack does not cover, you are free: the agent adds a tool by fixed rules, with a
short record of why ([architecture.md](architecture.md#purpose-table)).

## The stack

### Why Django and Granian, and not FastAPI?

Django's accounts, sessions and security middleware are mature, and many people and models know them well. Aquarium
uses Django for exactly that and keeps the business logic outside of it, in use cases that the CLI, the API and the
jobs share. Granian runs one small server per web worker, which lets Aquarium Core add, drain or renew a single
worker while the others keep serving ([architecture.md](architecture.md#processes)).

### Why Tabler and Bootstrap, and not Tailwind?

Tabler gives a clean, calm look that was made for application interfaces, and it brings the parts such a program
shows: cards with figures, states, empty states, timelines. Aquarium uses only its Sass. The behavior stays with
Vue, and the whole look lives in one file of design tokens, so a program changes its colors and fonts in one place.
A second styling system alongside it would mean two ways to build every screen
([architecture.md](architecture.md#the-interface)).

### Why SQLite inside and a database server only outside?

Internal data, such as accounts, settings, jobs and the audit log, is what the program needs to run. It is bounded
and belongs to the container. Keeping them in SQLite means there is no second container to run, to back up and to keep
in step. External data, the data your program works on, is another matter: it can live in files on `/data` or in an
external database, reached through a gateway ([data.md](data.md#inside-and-outside)).

<!-- aquarium:begin block external-db -->
<!-- aquarium:begin part database-servers -->
### Can I change the external database later?

Yes, and the data comes along. A backup made on one of the four databases restores into any of the others, with every
value, key and counter. The steps are in [data.md](data.md#moving-to-another-database).

<!-- aquarium:end part database-servers -->
<!-- aquarium:end block external-db -->
<!-- aquarium:begin variant reef -->
### Why not plain SQLite, with one writer at a time?

Plain SQLite lets one connection write at a time, and every other writer waits for it. In an Aquarium program, the web
workers, the jobs and the command line all write. With sqlite-multiwriter, each transaction works on a snapshot of its
own, and only two that touch the same page conflict. The load test in the verify and full gates runs against exactly
this ([operations.md](operations.md#load-test)).

### Why TinyDB next to SQLite?

They do different jobs. TinyDB holds documents without a fixed structure that are mostly read, which every process
keeps in memory with a query cache; everything relational, counters and values that change often stay in SQLite
([data.md](data.md#documents)).

<!-- aquarium:end variant reef -->
### Why no Redis and no Celery?

Both are good tools, and both mean more moving parts to run and to watch. For one container on one machine, files on
a tmpfs do what the cache needs, and a queue in the database does what the jobs need. Each job runs as a process of
its own, and work that was interrupted can continue after a restart, which matters on machines that reboot for
updates ([architecture.md](architecture.md#processes)).

### Why polling instead of WebSockets?

With several processes, live connections need a shared channel between them, which would be another service.
Progress every few seconds does not need that. A poll with an ETag costs almost nothing while nothing changes
([api.md](api.md#polling)).

### Why two ORMs?

Because of the Glass Wall. Django's ORM serves the internal data, SQLAlchemy serves an external database, and each is
made for its side. No code crosses from one to the other, and a structural test keeps it that way
([architecture.md](architecture.md#the-glass-wall)).

### Why does the Aquarium CLI have its own syntax and commands?

Many CLIs bring their own, slightly different syntax and commands. The Aquarium CLI follows established conventions for
flags, exit codes and JSON output, and keeps a charm of its own where it makes sense. More important than the exact
words is one fixed vocabulary across every Aquarium program: a closed set of verbs, each with one meaning and without
aliases (`dir` lists, `type` shows one object, and `new`, `edit`, `del` and `ren` do what they say). An agent reads the
command reference once and knows every program built on Aquarium; for people, every command has `--help`
([cli.md](cli.md#verbs)).

## Building and updating

### Why does a new package wait 5 days, and what about an urgent security fix?

Most malicious releases are found and pulled within hours or a few days, before a build can take them, so new
versions are taken only once they are 5 days old. A security fix never waits: it is taken at once, for that one
package ([build.md](build.md#why-lock-files-checksums-and-a-waiting-time)).

### Why is the first build so large?

The image brings everything the program needs, pinned and checked, so that it starts in seconds, runs offline and
runs exactly what was tested. The first build downloads and checks it all once; later builds come from Docker's cache
([build.md](build.md#why-the-image-brings-everything)).

### How do I update an installed program, and go back?

Start the new image on the same volumes. The program backs up first and then migrates; if a migration fails, it restores
the data as it was and says so. Going back after a successful update restores the backup the update made
([installation.md](installation.md#updates)).

### How do fixes to Aquarium reach my project?

`scripts/update_standards apply` replaces only the files that belong to the template: the skills, the pointer files, the
marked blocks of `AGENTS.md` and the chat package in `chat/`. Fixes and changes to the code of the foundation come with
every release that has them, a patch release too, as steps under `### Code changes` in the changelog, security fixes
first, and your agent carries them out in your project as a step of its own ([build.md](build.md#standards-updates)). A project
that is several releases behind takes them one after the other; none is skipped.

## Running it

### Where does my data live, and what does a backup hold?

`/config` holds the program's own data, including the databases, and must be a local disk; `/data` holds the backups and
the external data the program works on and may be a share ([data.md](data.md)). A backup holds `/config`, not the
working data on `/data` ([backup.md](backup.md#what-a-backup-contains)).
<!-- aquarium:begin block external-db -->

With an external database of its own, every backup also holds all of its tables
([backup.md](backup.md#what-a-backup-contains)).
<!-- aquarium:end block external-db -->

### Does it run on a NAS?

Yes, on every system that runs containers: Unraid, TrueNAS SCALE, Synology, Portainer, CasaOS or plain Docker
Compose. The template ships no ready-made files for these systems; your agent writes them for your program in the
setup step ([installation.md](installation.md#running-on-another-system)).

### Can it run on a server in the cloud?

Yes: on a virtual server, a root server or a cloud provider's virtual machine with Linux and Docker, as one container
with a reverse proxy in front and `/config` on a disk of the server, never on a network file system
([installation.md](installation.md#a-server-in-the-cloud)).

### Can it run on several machines, or on a GPU?

No. One container works with the data of one installation at a time, and a second one on the same data is refused, so
there is no scaling across machines, and the program computes on the CPU only
([troubleshooting.md](troubleshooting.md#limits)). For more load, give the one container more cores and memory.
<!-- aquarium:begin template -->

Aquarium Atoll, the large variant with several containers and room for a GPU, is planned.
<!-- aquarium:end template -->

### I forgot my password.

An administrator sets a new one in the terminal: `docker exec -it <container> aquarium edit password <name>`. It
signs the user out everywhere ([operations.md](operations.md#web-interface)).

## Your program's code

### Where does a new function start?

In the catalog of commands: one entry gives the command, the endpoint of the API and the tool for agents. The use
case, its port and its adapter follow the layers ([architecture.md](architecture.md#a-new-function),
[development.md](development.md#a-new-module-use-case-or-adapter)).

### Can a job wait for a person, for example for an approval or a one-time code?

Yes. A command marked `approval` asks its question and its job waits, without a process, until somebody approves it
with `approve job` or on the status page, rejects it, or the time is over. A request that is itself data of the program,
for example with several approvers, gets a table and two commands of its own
([guide-jobs.md](../.agents/skills/aquarium-backend/references/guide-jobs.md#5-work-that-waits-for-a-person)).

### Can my program call several servers of the same kind?

Yes. A need in `connections.needs` marked `multiple: true` accepts several named connections, each with its own address
and secret; an administrator creates them, and the code reaches each by its name
([configuration.md](configuration.md#connections)).

### A library brings its own HTTP client. May I use it?

Yes, through the one way out: the library gets a transport from `app.platform.outgoing`, so that its calls pass the same
checks as every other call ([architecture.md](architecture.md#calls-to-other-services)).

## See also

- [README.md](README.md): every document in one sentence.
- [installation.md](installation.md): step by step from nothing to a running program.
- [troubleshooting.md](troubleshooting.md): every known problem with what helps, and the limits.
- [architecture.md](architecture.md): how the program is built.
