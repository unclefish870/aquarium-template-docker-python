#!/usr/bin/env python3
"""The lock before a command of an agent: what goes past the checks does not run.

The hooks before a tool call of Claude Code, Antigravity and Gemini CLI give it every shell
command an agent wants to run (MAINTAINING.md, Locks):

- refused: what switches the Git hooks off (`--no-verify`, `git commit -n`, another
  `core.hooksPath`), a push of more than one named branch or tag (`--tags`, `--all`, `--mirror`,
  `--follow-tags`), a release made or changed by hand (`gh release create|edit|upload`), and the
  same through `gh api`, where a branch or tag made there would pass by `check_push.py` too;
- asked: what the maintainer decides, once each: to cancel, delete or repeat a run, to delete a
  release, to switch a workflow on or off, and every other deletion through `gh api`;
- checked: `gh pr create` and `gh workflow run` start a run on GitHub without a push, so they
  run only when check_push.py lets the branch through.

Everything else passes without an answer, and the tool's own permissions decide. The command is
read as a shell reads it: only what would run counts, never a text that mentions it. A command
this check cannot read ends in a question when it names git or gh, never in silence: Antigravity
takes an answer it does not understand, and a hook that fails, as a yes.

    python3 scripts/maintain/guard_command.py claude|antigravity|gemini    the call on stdin

It stops haste, not malice: a script that holds such a command still runs, and there the hook
before a push and the rules of the repository on GitHub decide. The setup step removes it and its
hooks from every program (SET-04).

Python 3.9 or newer, the standard library only.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar, NamedTuple

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

from maintain import check_push  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ("claude", "antigravity", "gemini")
SECONDS = 100  # below the time the hooks get: a hook that runs out of time locks nothing
DEPTH = 8  # shells within shells
DENY = "deny"
ASK = "ask"
CHECK = "check"

_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
# Words before a command that do not change which command runs.
_KEYWORDS = frozenset({"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "("})
# Programs that run the command after them, with their options that take a value.
_WRAPPERS = {
    "env": ("-u", "--unset", "-C", "--chdir"),
    "exec": ("-a",),
    "command": (),
    "builtin": (),
    "time": ("-f", "-o"),
    "timeout": ("-k", "--kill-after", "-s", "--signal"),
    "nohup": (),
    "nice": ("-n", "--adjustment"),
    "ionice": ("-c", "-n"),
    "setsid": (),
    "stdbuf": ("-i", "-o", "-e"),
    "sudo": ("-u", "-g", "-h", "-p"),
    "xargs": ("-n", "-I", "-P", "-L", "-d", "-a", "-s", "-E"),
}
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
_DURATION = re.compile(r"\d+(?:\.\d+)?[smhd]?")
_GIT_VALUES = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
)
_HOOKS_PATH = "core.hookspath"
# The options of a push that send more than the branch or tag it names, with their shortest form.
_MANY = (
    ("--tags", "--ta"),
    ("--all", "--al"),
    ("--mirror", "--m"),
    ("--branches", "--b"),
    ("--follow-tags", "--fol"),
)
_OTHER_HOOKS = "another core.hooksPath switches the checks of Git off"
_OWN_HOOKS = "scripts/hooks"  # what scripts/dev sets
_API_VALUES = frozenset(
    {"-X", "--method", "-H", "--header", "-f", "--raw-field", "-F", "--field", "--input", "-q"}
    | {"--jq", "-t", "--template", "--cache", "-p", "--preview", "--hostname"}
)
_API_BODY = ("-f", "--raw-field", "-F", "--field", "--input")
_NAMES_ONE = re.compile(r"\b(?:git|gh)\b")


class Verdict(NamedTuple):
    """What happens to a command: DENY, ASK or CHECK, and why.

    CHECK looks at `branch`; `named` tells that the command names Aquarium's repository itself, so
    that it counts from every folder.
    """

    kind: str
    reason: str
    branch: str = ""
    named: bool = False


class UnreadableError(Exception):
    """A command this check cannot take apart."""


class _Reader:
    """Takes a command line apart as a shell does: the words of every command that would run."""

    def __init__(self, text: str, depth: int = 0, start: int = 0) -> None:
        if depth > DEPTH:
            raise UnreadableError("too many shells within each other")
        self.text = text
        self.at = start
        self.depth = depth
        self.found: list[list[str]] = []
        self.words: list[str] = []
        self.word: str | None = None  # None between two words
        self.target = False  # the next word is where a redirection goes, no word of the command
        self.heredocs: list[tuple[str, bool, bool, list[str]]] = []

    def read(self, *, inside: bool = False) -> list[list[str]]:
        """Every command of the text, those in substitutions and here-documents too.

        `inside` reads only up to the bracket that closes a substitution, and stands behind it.
        """
        level = 0
        while self.at < len(self.text):
            char = self.text[self.at]
            if char not in ";&|()\n":
                self._part(char)
                continue
            if self.text.startswith("&>", self.at):  # both streams into a file
                self._end_word()
                self.at += 1
                self._redirection()
                continue
            self._command()
            self.at += 1
            if char == "\n":
                self._bodies()
            level += {"(": 1, ")": -1}.get(char, 0)
            if inside and level < 0:
                break
        self._command()
        if inside and level >= 0:
            raise UnreadableError("a bracket without its end")
        if self.heredocs:
            raise UnreadableError("a here-document without its end")
        return self.found

    def _part(self, char: str) -> None:
        """One character of a word, or what it opens: a quote, a substitution, a redirection."""
        after = self.text[self.at + 1 : self.at + 2]
        if char == "$" and after == "'":
            self._ansi()
        elif char in self._OPENS:
            self._OPENS[char](self)
        elif char in "<>":
            self._redirection()
        elif char.isspace():
            self._end_word()
            self.at += 1
        elif char == "#" and self.word is None:
            end = self.text.find("\n", self.at)
            self.at = len(self.text) if end < 0 else end
        else:
            self._add(char)
            self.at += 1

    def _add(self, text: str) -> None:
        self.word = (self.word or "") + text

    def _end_word(self) -> None:
        if self.word is not None:
            if not self.target:
                self.words.append(self.word)
            self.target = False
            self.word = None

    def _command(self) -> None:
        self._end_word()
        self.target = False
        if self.words:
            self.found.append(self.words)
            self.words = []

    def _escaped(self) -> None:
        """The character after a backslash; a line break there joins two lines."""
        if self.text[self.at + 1 : self.at + 2] != "\n":
            self._add(self.text[self.at + 1 : self.at + 2])
        self.at += 2

    def _nested(self, text: str) -> None:
        self.found += _Reader(text, self.depth + 1).read()

    def _commands_inside(self) -> None:
        inner = _Reader(self.text, self.depth + 1, self.at)
        self.found += inner.read(inside=True)
        self.at = inner.at

    def _single(self) -> None:
        end = self.text.find("'", self.at + 1)
        if end < 0:
            raise UnreadableError("a quote without its end")
        self._add(self.text[self.at + 1 : end])
        self.at = end + 1

    def _ansi(self) -> None:
        end = self.at + 2
        while end < len(self.text) and self.text[end] != "'":
            end += 2 if self.text[end] == "\\" else 1
        if end >= len(self.text):
            raise UnreadableError("a quote without its end")
        self._add(self.text[self.at + 2 : end])
        self.at = end + 1

    def _double(self) -> None:
        self.at += 1
        self._add("")
        while self.at < len(self.text):
            char = self.text[self.at]
            if char == '"':
                self.at += 1
                return
            if char == "\\":
                self._escaped()
            elif char in "$`":
                self._substitution()
            else:
                self._add(char)
                self.at += 1
        raise UnreadableError("a quote without its end")

    def _substitution(self) -> None:
        """`$(…)`, `` `…` `` and `${…}`; what it gives is unknown and stands as a null byte."""
        if self.text[self.at] == "`":
            end = self.at + 1
            while end < len(self.text) and self.text[end] != "`":
                end += 2 if self.text[end] == "\\" else 1
            if end >= len(self.text):
                raise UnreadableError("a backquote without its end")
            self._nested(self.text[self.at + 1 : end].replace("\\`", "`"))
            self.at = end + 1
        elif self.text.startswith("$((", self.at):
            self.at += 3
            self._closing("))")
        elif self.text.startswith("$(", self.at):
            self.at += 2
            self._commands_inside()
        elif self.text.startswith("${", self.at):
            self.at += 2
            self._substitutions_in(self._closing("}"))
        else:
            self.at += 1
            name = re.compile(r"\w+|[@*#?$!-]").match(self.text, self.at)
            if name is None:
                self._add("$")
                return
            self.at = name.end()
        self._add("\0")

    def _closing(self, end: str) -> str:
        """The text up to the bracket that closes `${` or `$((`; the reader stands behind it."""
        opening = {"}": "{", "))": "("}[end]
        start = self.at
        level = 0
        while self.at < len(self.text):
            char = self.text[self.at]
            if level == 0 and self.text.startswith(end, self.at):
                self.at += len(end)
                return self.text[start : self.at - len(end)]
            level += (char == opening) - (char == end[0])
            self.at += 2 if char == "\\" else 1
        raise UnreadableError(f"no {end} for what was opened")

    def _redirection(self) -> None:
        if self.text[self.at + 1 : self.at + 2] == "(":  # `<(…)`: a command whose output is a file
            self.at += 2
            self._commands_inside()
            self._add("\0")
            return
        if self.text.startswith("<<", self.at) and not self.text.startswith("<<<", self.at):
            self._heredoc()
            return
        if self.word is not None and self.word.isdigit():
            self.word = None  # the number of the stream
        self._end_word()
        sign = re.compile(r"(?:[<>]&-|(<<<|<>|<&|<|>>|>&|>\||>)[ \t]*)").match(self.text, self.at)
        self.at = sign.end() if sign else self.at + 1
        self.target = bool(sign and sign.group(1))  # `>&-` closes a stream and names nothing

    def _heredoc(self) -> None:
        sign = re.compile(r"<<(-?)[ \t]*(\\?)(['\"]?)([^\s'\"<>;&|()]+)\3").match(
            self.text, self.at
        )
        if sign is None:
            raise UnreadableError("a here-document without a word for its end")
        if self.word is not None and self.word.isdigit():
            self.word = None
        self._end_word()
        quoted = bool(sign.group(2) or sign.group(3))
        self.heredocs.append((sign.group(4), bool(sign.group(1)), quoted, self.words))
        self.at = sign.end()

    def _bodies(self) -> None:
        """The here-documents after a line: text, unless a shell reads it or it substitutes."""
        for end, dashed, quoted, reader in self.heredocs:
            lines = []
            while True:
                if self.at >= len(self.text):
                    raise UnreadableError("a here-document without its end")
                stop = self.text.find("\n", self.at)
                stop = len(self.text) if stop < 0 else stop
                line = self.text[self.at : stop]
                self.at = stop + 1
                if (line.lstrip("\t") if dashed else line) == end:
                    break
                lines.append(line)
            body = "\n".join(lines)
            command = unwrapped(reader)
            if command and _name(command[0]) in _SHELLS:
                self._nested(body)
            elif not quoted:
                self._substitutions_in(body)
        self.heredocs = []

    def _substitutions_in(self, body: str) -> None:
        inner = _Reader(body, self.depth + 1)
        while inner.at < len(body):
            if body[inner.at] == "\\":
                inner.at += 2
            elif body.startswith("$(", inner.at) or body[inner.at] == "`":
                inner._substitution()
            else:
                inner.at += 1
        self.found += inner.found

    _OPENS: ClassVar[dict[str, Callable[[_Reader], None]]] = {
        "\\": _escaped,
        "'": _single,
        '"': _double,
        "$": _substitution,
        "`": _substitution,
    }


def _name(word: str) -> str:
    return word.rsplit("/", 1)[-1]


def unwrapped(words: list[str]) -> list[str]:
    """The command itself, without keywords, assignments and programs that only start it."""
    rest = list(words)
    while rest:
        if rest[0] in _KEYWORDS or _ASSIGNMENT.match(rest[0]):
            rest.pop(0)
            continue
        values = _WRAPPERS.get(_name(rest[0]))
        if values is None:
            return rest
        rest.pop(0)
        while rest and (
            rest[0].startswith("-") or _DURATION.fullmatch(rest[0]) or _ASSIGNMENT.match(rest[0])
        ):
            if rest.pop(0) in values and rest:
                rest.pop(0)
    return rest


def _is(word: str, option: str, shortest: str) -> bool:
    """Whether `word` is a long option or a beginning of it that Git takes for it."""
    return word.startswith(shortest) and option.startswith(word)


def _options(words: list[str], values: frozenset[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """The options of a command with their values, and what is no option."""
    options: list[tuple[str, str]] = []
    others: list[str] = []
    rest = iter(words)
    for word in rest:
        if word == "--":
            others += rest
        elif word.startswith("--") and "=" in word:
            name, _, value = word.partition("=")
            options.append((name, value))
        elif word in values:
            options.append((word, next(rest, "")))
        elif len(word) > 2 and word[:2] in values and word[1] != "-":  # noqa: PLR2004 - `-XPOST`
            options.append((word[:2], word[2:].lstrip("=")))
        elif word.startswith("-") and word != "-":
            options.append((word, ""))
        else:
            others.append(word)
    return options, others


def _short_n(word: str, values: str, attached: str) -> tuple[bool, bool]:
    """Whether `-n` stands in the short options of `word`, and whether the next word is a value.

    `values` are the letters that take a value, `attached` those whose value may only follow them
    in the same word.
    """
    for place, letter in enumerate(word[1:], start=2):
        if letter == "n":
            return True, False
        if letter in values:
            return False, place == len(word)
        if letter in attached:
            break
    return False, False


# The options of the commands with hooks whose value is the next word: letters, letters whose value
# only follows them in the same word, and long ones. A value that reads like an option is none.
_HOOKED: dict[str, tuple[str, str, frozenset[str]]] = {
    "commit": (
        "mFCct",
        "Su",
        frozenset(
            {"--message", "--file", "--author", "--date", "--template", "--reuse-message"}
            | {"--reedit-message", "--fixup", "--squash", "--trailer", "--cleanup"}
        ),
    ),
    "push": ("o", "", frozenset({"--push-option", "--repo", "--receive-pack", "--exec"})),
    "merge": ("mFsX", "S", frozenset({"--file", "--strategy", "--strategy-option"})),
    "rebase": ("xsX", "SC", frozenset({"--exec", "--onto", "--strategy", "--strategy-option"})),
    "am": ("", "SCp", frozenset()),
    "pull": ("sX", "S", frozenset({"--strategy", "--strategy-option"})),
}


def _skips_hooks(verb: str, words: list[str]) -> bool:
    """Whether `git <verb>` runs without its hooks: --no-verify, or -n where it means that."""
    if verb not in _HOOKED:
        return False
    letters, attached, long = _HOOKED[verb]
    rest = iter(words[: words.index("--")] if "--" in words else words)
    for word in rest:
        if _is(word, "--no-verify", "--no-ver"):
            return True
        takes_next = word in long
        if word.startswith("-") and not word.startswith("--"):
            found, takes_next = _short_n(word, letters, attached)
            if found and verb in {"commit", "am"}:
                return True
        if takes_next:
            next(rest, None)
    return False


def _changes_hooks_path(words: list[str]) -> bool:
    """Whether `git config` sets or removes core.hooksPath, except to the repository's own."""
    _, others = _options(words, frozenset({"-f", "--file", "--blob", "--type", "--default"}))
    if not any(word.lower() == _HOOKS_PATH for word in others):
        return False
    if others[0] in {"get", "list"} or any(w.startswith("--get") for w in words):
        return False
    if others[0] == "unset" or any(w.startswith("--unset") for w in words):
        return True
    return others[-1] != _OWN_HOOKS and (others[0] == "set" or len(others) > 1)


def _git(words: list[str]) -> Verdict | None:
    rest = list(words)
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        value = rest.pop(0) if option in _GIT_VALUES and rest else option.partition("=")[2]
        if value.lower().startswith(_HOOKS_PATH):
            return Verdict(DENY, _OTHER_HOOKS)
    if not rest:
        return None
    verb, rest = rest[0], rest[1:]
    if _skips_hooks(verb, rest):
        return Verdict(DENY, f"`git {verb}` without its hooks goes past the checks")
    if verb == "config" and _changes_hooks_path(rest):
        return Verdict(DENY, _OTHER_HOOKS)
    if verb == "push" and any(_is(word, *option) for word in rest for option in _MANY):
        return Verdict(DENY, "a push names its one branch or tag, never all of them")
    return None


_RELEASE = (
    "a release is made only as maintaining/release.md says: the tag, the draft of the CI, "
    "`scripts/update_toolchain release`, then `python3 scripts/standards_release.py publish`"
)
_RUN = "the maintainer decides whether a run is canceled, deleted or repeated"
_WORKFLOW = "the maintainer decides whether a workflow is switched on or off"
_DELETION = "the maintainer decides on every deletion on GitHub"
_UNSEEN = "the maintainer decides on a call whose content stands in a file this check does not read"
_GH: dict[tuple[str, ...], Verdict] = {
    ("release", "create"): Verdict(DENY, _RELEASE),
    ("release", "new"): Verdict(DENY, _RELEASE),
    ("release", "edit"): Verdict(DENY, _RELEASE),
    ("release", "upload"): Verdict(DENY, _RELEASE),
    ("release", "delete"): Verdict(ASK, _DELETION),
    ("release", "delete-asset"): Verdict(ASK, _DELETION),
    ("run", "cancel"): Verdict(ASK, _RUN),
    ("run", "delete"): Verdict(ASK, _RUN),
    ("run", "rerun"): Verdict(ASK, _RUN),
    ("workflow", "disable"): Verdict(ASK, _WORKFLOW),
    ("workflow", "enable"): Verdict(ASK, _WORKFLOW),
}
# What starts a run without a push, with the options that name its branch.
_STARTS: dict[tuple[str, ...], tuple[str, str]] = {
    ("pr", "create"): ("-H", "--head"),
    ("pr", "new"): ("-H", "--head"),
    ("workflow", "run"): ("-r", "--ref"),
}


# The same through `gh api`: the path of a call that changes something, the verdict, and the field
# that names the branch of a run.
_REF = "a branch or tag changes only by `git push`, where it is checked"
_API = (
    (r"/releases(?:/|$)", Verdict(DENY, _RELEASE), ""),
    (r"/git/refs(?:/|$)|/contents/|/merges$", Verdict(DENY, _REF), ""),
    (r"/actions/runs/[^/]+/(?:force-)?(?:cancel|rerun)", Verdict(ASK, _RUN), ""),
    (r"/actions/jobs/[^/]+/rerun$", Verdict(ASK, _RUN), ""),
    (r"/actions/workflows/[^/]+/(?:disable|enable)$", Verdict(ASK, _WORKFLOW), ""),
    (r"/actions/workflows/[^/]+/dispatches$", Verdict(CHECK, ""), "ref"),
    (r"/pulls$", Verdict(CHECK, ""), "head"),
)


def _api_request(words: list[str]) -> tuple[str, str, dict[str, str], bool]:
    """The method, the path and the fields of a call of `gh api`, and whether a file holds some."""
    options, others = _options(words, _API_VALUES)
    path = "/" + others[0].split("?")[0].strip("/") if others else ""
    fields = {}
    unseen = False
    for name, value in options:
        if name in _API_BODY:
            key, _, content = value.partition("=")
            fields[key] = content
            unseen |= name == "--input" or (name in {"-F", "--field"} and content.startswith("@"))
    methods = [value.upper() for name, value in options if name in {"-X", "--method"}]
    return (methods or ["POST" if fields else "GET"])[-1], path, fields, unseen


def _graphql(query: str, unseen: bool) -> Verdict | None:
    """The verdict on a call of GraphQL by the changes its text names."""
    if unseen:
        return Verdict(ASK, _UNSEEN)
    if not re.search(r"\bmutation\b", query):
        return None
    if re.search(r"\b(?:createRef|updateRefs?|createCommitOnBranch|mergeBranch)\s*\(", query):
        return Verdict(DENY, _REF)
    if re.search(r"\bcreatePullRequest\s*\(", query):
        return Verdict(DENY, "a pull request is made by `gh pr create`, where it is checked")
    return Verdict(ASK, _DELETION) if re.search(r"\bdelete\w+\s*\(", query) else None


def _gh_api(words: list[str]) -> Verdict | None:
    method, path, fields, unseen = _api_request(words)
    called = re.match(r"/repos/([^/]+/[^/]+)", path)
    repository = called.group(1) if called else ""
    if path == "/graphql":
        return _graphql(fields.get("query", ""), unseen)
    if method == "GET" or _elsewhere(repository):
        return None
    if method == "DELETE":
        return Verdict(ASK, _DELETION)
    for pattern, found, branch in _API:
        if re.search(pattern, path):
            if found.kind == CHECK and unseen:
                return Verdict(ASK, _UNSEEN)
            named = bool(repository) and not _placeholder(repository)
            return found._replace(branch=fields.get(branch, "").rsplit(":", 1)[-1], named=named)
    return None


def _placeholder(repository: str) -> bool:
    """Whether gh fills in the repository of the folder: `{owner}/{repo}`, `:owner/:repo`."""
    return any(part.startswith(("{", ":")) for part in repository.split("/"))


def _elsewhere(repository: str) -> bool:
    """Whether a command names another repository than Aquarium's own; a placeholder is this one."""
    return bool(repository) and not (
        "\0" in repository or _placeholder(repository) or check_push.is_template(repository)
    )


def _subcommand(words: list[str]) -> tuple[str, ...]:
    """The group and the command of a call of `gh`, `pr` and `create`, as gh finds them.

    Before the command every option takes the next word as its value, unless it has one with `=`
    or directly after its letter: `gh pr --title x create` creates a pull request.
    """
    found: list[str] = []
    rest = iter(words)
    for word in rest:
        if word == "--" or len(found) == 2:  # noqa: PLR2004 - the group and the command
            break
        if not word.startswith("-"):
            found.append(word)
        elif "=" not in word and (word.startswith("--") or len(word) == 2):  # noqa: PLR2004 - `-R`
            next(rest, None)
    return tuple(found)


def _gh(words: list[str]) -> Verdict | None:
    options, others = _options(words, frozenset({"-R", "--repo"}))
    named_repository = [value for name, value in options if name in {"-R", "--repo"}]
    if any(name in {"--help", "-h"} for name, _ in options) or any(
        map(_elsewhere, named_repository)
    ):
        return None
    if others[:1] == ["api"]:
        return _gh_api(words[words.index("api") + 1 :])
    for named in (_subcommand(words), tuple(others[:2])):
        if named in _GH:
            return _GH[named]
        if named in _STARTS:
            options, _ = _options(words, frozenset({"-R", "--repo", *_STARTS[named]}))
            branches = [value for name, value in options if name in _STARTS[named]]
            # Without a name, GitHub takes main for a workflow.
            branch = (branches or ["main" if named[0] == "workflow" else ""])[-1]
            return Verdict(CHECK, "", branch.rsplit(":", 1)[-1], bool(named_repository))
    return None


def _inner(name: str, words: list[str]) -> str | None:
    """The text that `eval` or `sh -c` runs as a command line of its own."""
    if name == "eval":
        return " ".join(words)
    if name in _SHELLS:
        for place, word in enumerate(words[:-1]):
            if re.fullmatch(r"-[a-z]*c[a-z]*", word):
                return words[place + 1]
    return None


def _judge(words: list[str], depth: int) -> list[Verdict]:
    """The verdicts on one command; a name in a variable may be git as well as gh."""
    command = unwrapped(words)
    if not command:
        return []
    name, rest = _name(command[0]), command[1:]
    inner = _inner(name, rest)
    if inner is not None:
        return verdicts(inner, depth + 1)
    found = None
    if name == "git" or "\0" in name:
        assigned = [word.lower() for word in words if _ASSIGNMENT.match(word)]
        switched = any(_HOOKS_PATH in word for word in assigned)
        found = Verdict(DENY, _OTHER_HOOKS) if switched else _git(rest)
    if name == "gh" or "\0" in name:
        found = found or _gh(rest)
    return [found] if found else []


def verdicts(command: str, depth: int = 0) -> list[Verdict]:
    """The verdict on every command of a line that may not simply run.

    Raises:
        UnreadableError: When the command cannot be taken apart.
    """
    return [found for words in _Reader(command, depth).read() for found in _judge(words, depth)]


def command_in(tool: str, call: dict[str, object]) -> str:
    """The shell command of a tool call, in the form of each tool."""
    if tool == "antigravity":
        inner = call["toolCall"]
        return str(inner["args"]["CommandLine"])  # type: ignore[index]
    return str(call["tool_input"]["command"])  # type: ignore[index]


def checkout(call: dict[str, object], first: list[str]) -> Path | None:
    """The checkout of Aquarium the command runs in; None in another repository.

    A worktree has a branch and a green state of its own; `first`, the first command of the line,
    may lead into one with `cd`. Outside of every repository it is the checkout of this file.
    """
    start = Path(str(call.get("cwd") or ROOT))
    if first[:1] == ["cd"] and len(first) == 2 and "\0" not in first[1]:  # noqa: PLR2004
        start = start / Path(first[1]).expanduser()
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder if (folder / "scripts/maintain/check_push.py").is_file() else None
    return ROOT


def _checked(found: Verdict, root: Path | None, seconds: float) -> Verdict | None:
    """CHECK becomes nothing when check_push.py lets the branch through, else DENY."""
    if root is None and not found.named:
        return None  # a pull request or a run of another repository
    if "\0" in found.branch:
        return Verdict(DENY, "name the branch itself, not a variable, so that it can be checked")
    script = (root or ROOT) / "scripts" / "maintain" / "check_push.py"
    done = subprocess.run(  # noqa: S603 - this repository's own check
        [sys.executable, str(script), "run", *([found.branch] if found.branch else [])],
        capture_output=True,
        text=True,
        timeout=seconds,
        check=False,
    )
    return Verdict(DENY, done.stderr.strip()) if done.returncode else None


def strictest(found: list[Verdict], root: Path | None) -> Verdict | None:
    """What counts for the whole line: a refusal, also one of the checks, then a question."""
    kinds = {one.kind: one for one in reversed(found)}  # the first of each kind
    if DENY in kinds:
        return kinds[DENY]
    end = time.monotonic() + SECONDS  # for all checks of the line together
    for one in dict.fromkeys(one for one in found if one.kind == CHECK):
        refused = _checked(one, root, max(1.0, end - time.monotonic()))
        if refused:
            return refused
    return kinds.get(ASK)


def answer(tool: str, found: Verdict | None) -> str:
    """The verdict in the form the tool's hook takes; without one, the tool decides itself."""
    if found is None:
        return "" if tool == "claude" else "{}"
    rule = "Never bypass it; show the maintainer (MAINTAINING.md, Locks)."
    reason = f"Aquarium's lock: {found.reason}. {rule}"
    if tool == "claude":
        output = {"hookEventName": "PreToolUse", "permissionDecision": found.kind}
        return json.dumps({"hookSpecificOutput": {**output, "permissionDecisionReason": reason}})
    # Antigravity's `ask` is silent once a command is on its list of allowed ones; `force_ask` asks.
    asked = "force_ask" if tool == "antigravity" else ASK
    return json.dumps({"decision": asked if found.kind == ASK else DENY, "reason": reason})


def judged(tool: str, given: str) -> Verdict | None:
    """The verdict on what the tool sent; whatever goes wrong ends in a question."""
    try:
        call = json.loads(given)
        command = command_in(tool, call)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return Verdict(ASK, f"this check could not read what the tool sent ({error!r})")
    try:
        found = verdicts(command)
        return strictest(found, checkout(call, _Reader(command).read()[0])) if found else None
    except (UnreadableError, RecursionError) as error:
        if not _NAMES_ONE.search(command):
            return None
        return Verdict(ASK, f"this check could not take the command apart ({error})")
    except Exception as error:
        return Verdict(ASK, f"this check failed ({error!r})")


def main(argv: list[str] | None = None) -> int:
    """Judge the call on standard input; always exit 0, since a tool takes a failure as a yes."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in TOOLS:
        sys.stderr.write(f"usage: guard_command.py {'|'.join(TOOLS)}\n")
        return 2
    text = answer(args[0], judged(args[0], sys.stdin.read()))
    if text:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
