# Documentation

Every document of the program with what it answers, in the order a newcomer reads them: first how to use and run
it, then how it is built, then the references. What the program is and how to start it is in the README of the
repository; how to report a vulnerability is in [SECURITY.md](../SECURITY.md).

| Document | What it answers |
| --- | --- |
| [faq.md](faq.md) | the questions readers ask before and while they use the program, each with a short answer and a link |
| [installation.md](installation.md) | the way from nothing to a running program; the Linux environment per computer, volumes, ports, secrets, updates and the way back, removal, other systems, the reverse proxy |
| [configuration.md](configuration.md) | which files configure the program, which settings users change, where a value comes from |
| [backup.md](backup.md) | what a backup holds, how to make, check and restore one, also into a new installation |
| [operations.md](operations.md) | how the program runs day by day: logs, exit codes, jobs, status, health, capacity, emergency modes, the web interface |
| [troubleshooting.md](troubleshooting.md) | every known problem with what you see, why and what helps, ordered by where it shows, and the limits the program does not overcome |
| [security.md](security.md) | the threat model: every input with its danger, the countermeasure, the code and the test |
| [architecture.md](architecture.md) | how the program is built: layers, modules, ports and adapters, processes, data flow |
| [why.md](why.md) | why Aquarium exists, the ideas it is built on, and the objections to its stack with their answers | <!-- aquarium:template -->
| [terms.md](terms.md) | every name Aquarium gives a thing, with its exact meaning | <!-- aquarium:template -->
| [decisions/](decisions/README.md) | the architecture decision records of Aquarium itself | <!-- aquarium:template -->
| [data.md](data.md) | where the data lives, the databases and their tables, migrations, exports |
| [development.md](development.md) | the dev container per computer and editor, the pitfalls on a Mac, the gates and the tests, the interface, the playground, and where a new module, use case or adapter starts |
| [build.md](build.md) | how the image and the interface are built, where every file comes from, keeping the packages current, the scripts for setup, building blocks, licenses and closing, releases and standards updates |
| [cli.md](cli.md) | every command with its arguments, options, exit codes and permission level (generated) |
| [api.md](api.md) | the HTTP API: signing in, results and errors, versions, paging, polling, limits |
| [openapi.json](openapi.json) | every endpoint of the HTTP API with its input and result (generated) |
| [mcp.md](mcp.md) | how an AI agent connects to the MCP server, locally and over the network | <!-- aquarium:block external-access -->
| [reference/](reference/) | Tabler's documentation of the interface parts the program loads, for reading without network |
