# Threats: from input to sink

How to find what can go wrong with a new input, and how the template's protections close it. The binding rules are
SEC-01 to SEC-04 and SEC-08; this guide is the way of working.

## 1. Know the context before looking for holes

Before judging a change, write down in a few lines (for yourself, or in the review):

- **Entries:** which commands, pages, API addresses, jobs, schedules, uploads, tools or services bring data in.
- **Who calls:** a signed-in account (with its role), the terminal (an administrator), an access from outside, an AI
  agent through MCP, a schedule (as its owner), a job (as the one who queued it).
- **Where data goes:** the core database, the program database, the documents, `/data` and the external folders, an
  external database, another service.
- **Trust boundaries:** the network to the Steward, the Steward to the workers, the program to a tool, the program to a
  service, the file system of the user's folders.

A finding is only as good as this picture. What you cannot see (the proxy in front, the user's NAS) stays a question,
never an assumption.

## 2. Inputs and their sinks

Every input from the threat model (SEC-01) with the sinks it usually reaches here, and the defense the template has at
each. "The module does" is the agent's part.

| Input | Sinks | Defense in the template | The module does |
| --- | --- | --- | --- |
| a file name from a user's folder | a path, a tool's argument, the log, a result | the file gateway (inside the area, no links), `--` or absolute paths, `log.escaped` | passes the `FileArea` path on; puts the name into a field, never into a message key |
| a file's content, metadata | a parser, a tool, memory | the tool timeout, the size of the file from the gateway | checks the size before reading; parses with a strict parser; treats the unknown as an error |
| an upload | `/data`, memory, another user | `transfer`: purpose, rights, size, endings, free space, pieces | registers an `UploadPurpose` whose `take` checks the content too (a CSV is parsed, not trusted) |
| a command's arguments | the use case, SQL, paths | the catalog's kinds (`INTEGER` up to 2⁶³−1, `CHOICE`, `PATH`), the parser | validates the business rules in the domain; `PATH` still goes through the gateway |
| an API body | the use case | JSON from the catalog's schema, the body limit, CSRF | nothing beyond the use case's checks |
| a setting | the program's behavior | `settings.xml` with its types, limits and choices, defusedxml, the schema | defines limits and choices for the setting (FMT); never a free text where a choice fits |
| a tool's output | a domain value, the log | UTF-8 with invalid bytes replaced, stderr shortened | parses it strictly into a domain value; `AdapterError("tool_output_invalid", …)` for anything else |
| a service's answer | a domain value, memory | `Outgoing`: time limits, answer limit, no foreign redirects | parses it as foreign input (a size, a schema); never `eval`, never its HTML into a page |
| a webhook or callback into the program | — | none: a webhook opens no door into the program (UI-20) | a callback is a new entry and needs its own design and review |
| an AI agent's call | any command up to its profile | MCP profiles, `reauthenticate` never a tool, `change="person"` settings | marks settings an agent must not change with `change="person"` |

## 3. Walking through a new module

Example: a module `photos` reads pictures from an external folder, takes their date and camera from the tool
`exiftool`, lets users upload pictures, and sends a summary to a photo service. One pass through it:

1. **Folder and names.** The pictures come through a `FileArea` of the external folder (read-only when the user chose
   so). A name like `-config.jpg` reaches `exiftool` after `--` and as an absolute path; in the log it is a field
   (`file=…`), escaped. Nothing joins strings into paths.
2. **Content.** A picture can be 2 GB or a crafted file. The module checks the size from the gateway against a setting
   (`photos.max_file_mb`, with a limit in `settings.xml`), and `exiftool` runs with the runner's timeout.
3. **The tool.** One wrapper, `ExiftoolTool` in `modules/photos/adapters/exiftool.py`, behind the port `MetadataReader`:
   the tool's absolute path in the image, the arguments as a list, `-json` for a parseable answer, the output parsed into
   `PhotoFacts`; a key it does not know is ignored, a value of the wrong type is `tool_output_invalid`. It describes
   itself (`name`, `path`, `facts()`) for the tool directory; the tool is added to the image as `aquarium-container`
   and `aquarium-stack` describe.

   ```python
   EXIFTOOL = Path("/usr/bin/exiftool")

   class ExiftoolTool:
       name = "exiftool"

       def __init__(self, runner: ToolRunner, tool: Path = EXIFTOOL) -> None:
           self._runner = runner
           self._tool = tool

       def read(self, path: LocalFile) -> PhotoFacts:
           result = self._runner.run(
               self._tool, ["-json", "-DateTimeOriginal", "-Model", "--", path.absolute()], item=str(path)
           )
           return parse_facts(result.stdout)
   ```

   The file store of the module gives the use case the file as the tool can open it, wherever the folder lies:
   `with self._store.for_tool(path) as file: facts = self._reader.read(file)`. Its adapter asks
   `parts.tool_files.source(area, path)`: a folder on a WebDAV or SFTP server works like a local one.

4. **The upload.** An `UploadPurpose` `photo`: for the level that may add pictures, endings `.jpg`, `.jpeg`, `.png`,
   the largest size a setting; its `take` reads the first bytes to check the type, so a renamed file is refused.
5. **The service.** The summary goes through `Outgoing` of the need `photo_service`; its token is a secret of the
   connection, set by an administrator (`aquarium-backend`, UI-20). The answer is read with a size limit and parsed into a domain value; an
   unexpected answer is an `AdapterError`, never retried as a command (only what does no harm twice is retried).
6. **Rights.** `dir photo` is `read`, `new photo` and `del photo` are `operate` with `requester=True`; a photo belongs
   to who added it, and the use case checks the owner (guide-access.md).
7. **Evidence.** Rows in `docs/security.md` for the folder, the tool, the upload and the service, each with its test
   (§5).

## 4. What Django gives, and where it stops

| Django gives | It does not cover |
| --- | --- |
| autoescaping in templates | text the program puts together outside a template; HTML from Markdown; `mark_safe`, `format_html` with user data |
| the ORM's parameters | `.raw()`, `.extra()`, `RawSQL`, `connection.cursor()` with strings put together; table or column names from input |
| CSRF for forms and the API | a view marked `csrf_exempt`; a change made by `GET` |
| password hashing, validators | where a password travels (command line, URL, log) |
| sessions and their cookie | who may do what with the session; records of other accounts |
| `ALLOWED_HOSTS` | a list of `*`; the program uses `web.allowed_hosts` and its own host check |
| `url_has_allowed_host_and_scheme` | redirects the code builds elsewhere; the program sends back only to its own addresses |

The template has set every Django protection it uses and tests it (SEC-08). The agent's part is the column on the
right: never step out of what the framework protects.

## 5. A row of `docs/security.md`

Every section of `docs/security.md` is a kind of input with its dangers, and a table of countermeasures:

```markdown
| Countermeasure | Where | Proven by |
| --- | --- | --- |
| `exiftool` gets every path after `--` and as an absolute path, so no name is read as an option; its output becomes `PhotoFacts`, anything else is `tool_output_invalid` | `src/app/modules/photos/adapters/exiftool.py` (`ExiftoolTool.read`, `parse_facts`) | `tests/unit/modules/photos/test_exiftool.py`: `test_a_name_like_an_option_is_read_as_a_file`, `test_unexpected_output_is_an_adapter_error` |
```

- **Countermeasure:** what is prevented and how, in one sentence a reader can check. Not "input is validated".
- **Where:** the file and the function or class, so the walk at the next milestone finds it.
- **Proven by:** the test file and the test's name; a test whose name says the claim. A claim without a test is a gap.
- **The section:** the kind of input (file names, file contents, settings, tool outputs, web requests, HTTP API and
  users, calls to other services, exhaustion, supply chain, the program's own errors). A new kind gets a section of its
  own with its dangers in one line.
- **A row of a building block** ends with `<!-- aquarium:block <name> -->`, a section of one with `begin`/`end` markers,
  so that removing the block removes the row (`aquarium-architecture`).
- **What stays** goes under "Known limits": what an attacker can still do, under which condition, and why it is
  accepted. A known limit the user should decide on is asked (AUT-02 W2).

## 6. Checklist for a new input

- [ ] I traced the value to every sink, not only to the first.
- [ ] Each sink has the template's defense, not one of my own.
- [ ] Size, time and count have a limit, from a setting with a range where the user may change it.
- [ ] Anything unexpected is an error with a message key, never a default or a silent skip.
- [ ] The value reaches the log only as a field, and never when it is a secret.
- [ ] The rows in `docs/security.md` name the code and the tests, and the tests exist and pass.
