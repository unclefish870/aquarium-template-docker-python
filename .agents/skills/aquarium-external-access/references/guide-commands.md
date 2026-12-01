# A command's face to the outside

What a script, a service and an AI agent see of a command, how the catalog entry decides it, how to keep it working
for them, and how to test it. The catalog entry itself, its verbs, arguments and results are in `aquarium-backend`;
this guide adds what the block `external-access` makes of them.

## 1. One entry, three ways out

A command in `src/app/catalog/commands.py` (or a module's catalog part) is, with the block kept:

- an endpoint `/api/v1/<verb>/<object>` that a bearer token may call when the token's role allows it (UI-18);
- an MCP tool `<verb>_<object>` (`dir_invoice`, `void_invoice`), or `<verb>` alone (`status`), locally and over the
  network (MCP-01);
- a line in `docs/openapi.json` whose `x-aquarium.outside` says whether a token may call it, and whose `security`
  names `bearer` and `oauth2` where it may.

The same use case runs behind all of them, with the same checks, the same audit and the same limits. So the question
for a new command is never "how do I expose it" but "are its flags right", because the flags are what the outside
reads.

```python
VOID_INVOICE = Command(
    verb="void",
    object="invoice",
    arguments=(Argument("number", Kind.TEXT, positional=True, required=True),),
    examples=("void invoice 2026-0042", "void invoice 2026-0042 --dry-run"),
    result=InvoiceReport,
    exit_codes=_COMMON,
    level=Level.OPERATE,     # a role with `operate` may run it; an access with `read` sees no tool
    changes_data=True,       # POST; readOnlyHint false; in the audit with the way `api` or `mcp`
    confirm=True,            # API: dry_run, then confirm; MCP: a preview until `yes: true`
    idempotent=True,         # voiding a void invoice changes nothing more
)
```

## 2. Choosing the flags

Go through them for every new or changed command; each answer is a line in the entry or none.

| Question | If yes |
| --- | --- |
| Who may run it? | `level` as low as fits (`read` < `operate` < `admin`); `admin` for what touches other accounts' things, the program's settings or users |
| Does it change data? | `changes_data=True`; it becomes `POST` and leaves the read-only tools |
| Does it delete or overwrite something that cannot come back? | `deletes_data=True` (the client marks the tool destructive), `confirm=True` and a dry run that tells the truth |
| Does calling it twice change nothing more than once? | `idempotent=True`, only on a command that changes data (a test holds it): `set` to a value, `del` of a thing, `void` of a void invoice; never `new` |
| Does it reach a tool, a file outside `/config` or the network? | `open_world=True` |
| Does it run longer than a request may? | `queued=True` (DAT-10): the API answers `202`, the tool its job's number |
| Is it expensive to answer? | `calls_per_minute`; it counts per user and in addition per access |
| Does it act on the sign-in itself (password, second factor, recovery)? | `reauthenticate=True`; it is never a tool and refused to a token |
| Does it take a password or another secret? | the argument's kind `SECRET`; it is never a tool |
| Must a script or an agent never run it, whatever its role? | `inside_only=True` (below) |

**`inside_only`** keeps a command from both doors for every role, `admin` too. It is for commands whose misuse a role
cannot limit:

- managing the accesses themselves (`new access`, `dir access`, `del access`), so that a token never makes or lists
  tokens;
- what holds secrets of other services (the connections and webhooks of the block `external-connections`);
- a command of the program that hands out a secret, a key or a way in, or that would let a leaked token widen its
  own reach.

It is not for "only administrators should do this" (that is `level=Level.ADMIN`) nor for "this is dangerous" (that
is `deletes_data`, `confirm` and a dry run). The field is the block's: write it with the line marker, so that the
prune removes it with the block.

```python
    inside_only=True,  # aquarium:block external-access
```

## 3. Texts for agents

An agent knows a tool only by its name, its description and its input schema. The description is the command's
English `command.<key>.summary` and `command.<key>.description` from `config/frontend/i18n/en.json`; the program adds
how a job is followed and that the tool asks first. Each argument's text is `command.<key>.arguments.<name>`.

- **Summary:** what it does, in a few words, starting with a verb ("Void an invoice").
- **Description:** what it changes, what it returns, what it needs first, and which other tool comes next ("The
  number comes from dir_invoice."). Name tools by their tool name, arguments by their parameter name.
- **Arguments:** the unit, the format, the allowed range, the default and what it means when left out.
- No "you", no marketing, nothing the schema already says twice. The texts serve `--help`, `docs/cli.md` and the API
  reference too (CLI-11).

## 4. Tests

The tools and the open operations are generated, so the generic tests cover every command already:
`tests/unit/entrypoints/mcp/test_mcp_tools.py` (every command is a tool or has a reason not to be one, profiles,
annotations, schemas), `tests/integration/test_outside_api_schema.py` (Schemathesis on every open operation with an
access's token). A new command needs no test of its own for being a tool.

It needs one when its face to the outside is a decision:

| The command | The test proves |
| --- | --- |
| `inside_only` | it is no tool for any profile or role, and the API answers `403` to a token |
| a level that matters (`admin` work, other accounts' records) | an access of a lower role gets no tool and `403`; an access of an administrator still never reaches `admin` |
| it changes data and agents will call it | the change through MCP is in the audit with the way `mcp` |
| `confirm` with a dangerous effect | without `yes` the tool changes nothing and shows the preview |

The helpers (`tests/support/mcp_client.py`): `access_token(web, user, role)` creates an access through the store and
returns its token; `tool_names(web, token)` lists the tools over the network; `call_tool(web, token, "void_invoice",
number="2026-0042", yes=True)` calls one. For the local server, the fixture `agents` of
`tests/integration/test_mcp_program.py` gives `agents.listed("read")` and `agents.call("operate")`.

```python
def test_an_access_never_voids_an_invoice_with_the_role_read(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben"))
    token = access_token(browser, "ben", "read")
    assert "void_invoice" not in tool_names(browser, token)
    refused = browser.client.post(
        "/api/v1/void/invoice",
        data=json.dumps({"number": "2026-0042", "confirm": True}),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )
    assert refused.status_code == 403
```

A token is made in the test and never written into a file. Run only what the change touches, once:

```bash
scripts/dev scripts/generate_docs.py
scripts/dev pytest tests/unit/entrypoints/mcp tests/integration/test_mcp_program.py
scripts/dev pytest tests/integration/test_outside_access_program.py   # roles, door, audit
scripts/dev pytest tests/integration/test_outside_api_schema.py       # after a change of an open operation
```

## 5. Keeping it compatible

Scripts and agents parse names, arguments, `--json` fields and exit codes; an agent that learned a tool calls it by
name. Find what changed for them since the last version:

```bash
git describe --tags --abbrev=0 --match 'v[0-9]*'          # the last version
git diff <tag> -- docs/openapi.json docs/cli.md          # what the outside sees
scripts/dev python3 scripts/api_stability.py             # oasdiff against the last stable version (from 1.0.0)
```

| The change | Compatible way |
| --- | --- |
| a better name for a command or an argument | keep the name; improve the summary and description |
| a new argument | optional, with a default that keeps the old behaviour |
| a new value in a result | a new field; never a changed type or meaning of an old one |
| a choice gets a new value | add it; never remove one |
| a command does something else now | a new command beside it; the old one stays until a MAJOR version |
| a command should leave the outside (`inside_only`, a higher level) | breaking for those who call it: a MAJOR version, said in the changelog's migration section |

From `1.0.0` on, a change oasdiff rates breaking fails the fast gate; it waits for `/api/v2/`. Before `1.0.0` nothing
is compared, but a user's script breaks all the same: the changelog names it (`aquarium-release`). Never switch the
check off, never edit `docs/openapi.json` by hand to pass it: it is generated, and a test compares it.

## 6. Checklist

- [ ] The flags of §2 answered; `inside_only` with its marker where it applies.
- [ ] The English summary, description and argument texts written for an agent.
- [ ] `scripts/dev scripts/generate_docs.py` run; the diff of `docs/openapi.json` read (`x-aquarium.outside`, `security`).
- [ ] The tool list of a `read` and an `operate` access as expected (`tool_names`, or `agents.listed`).
- [ ] The tests of §4 where the face is a decision; the touched tests run once.
- [ ] Nothing breaking for the outside, or the breaking change planned as such.
- [ ] `docs/api.md` and `docs/mcp.md` still true (a new kind of answer, a new limit, a new closed command).
