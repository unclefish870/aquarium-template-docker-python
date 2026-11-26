"""The verbs of the Aquarium CLI (CLI-04, CLI-10): one fixed meaning each, never a second name.

A command takes a verb of CLI-04 or one of the program's own in `OWN`; the catalog refuses any
other and every forbidden word. The rule texts hold the same lists; a test keeps them equal.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

# The verbs the template builds (CLI-04, the first table).
FIXED = frozenset({
    "dir", "type", "new", "edit", "del", "copy", "move", "ren", "find", "tree", "set", "backup",
    "restore", "verify", "run", "stop", "cont", "retry", "hold", "unhold", "undo", "import",
    "export", "migrate", "health", "status", "serve", "shell", "mcp", "manage",
})  # fmt: skip

# The verbs for functions a program adds (CLI-04): the template builds none of them.
FOR_ADDED_FUNCTIONS = frozenset({
    # recycle bin, versions and archive
    "undelete", "expunge", "purge", "revert", "archive", "retrieve", "compact",
    # protection and access
    "guard", "unguard", "grant", "revoke", "suspend", "reinstate", "encrypt", "decrypt", "sign",
    # review and work items
    "submit", "approve", "reject", "close", "reopen", "assign", "unassign", "publish",
    "unpublish",
    # marks and order
    "tag", "untag", "flag", "unflag", "pin", "unpin", "rate", "renum", "swap", "shuffle",
    # joining, splitting, comparing
    "merge", "split", "link", "unlink", "collate", "compare", "reconcile", "resolve",
    # many objects and derived data
    "replace", "reindex", "count", "sum", "average", "compute", "render", "classify",
    "summarize", "translate", "check", "repair",
    # content and formats
    "convert", "compress", "expand", "extract", "strip", "anonymize", "redact", "rotate",
    "scale", "crop", "trim",
    # people and the outside
    "send", "wall", "invite", "subscribe", "unsubscribe", "connect", "disconnect",
    "synchronize", "ping", "discover", "allocate", "deallocate", "avail", "renew",
    # media and devices
    "print", "plot", "play", "record", "say", "scan",
    # money
    "post", "void", "charge", "refund",
    # jobs
    "step", "skip", "wait", "chain", "defer", "nice", "drain", "tail", "monitor",
})  # fmt: skip


@dataclass(frozen=True, slots=True)
class OwnVerb:
    """A verb of the program's own, made after CLI-10 when no verb of CLI-04 fits.

    Its meaning is the text `verb.<name>` in every UI language (UI-15).

    Attributes:
        name: The verb: one word of the letters a to z, imperative, written out.
        unlike: The verbs nearest in meaning, each with the sentence that tells the two apart
            (the check for doubles of CLI-10); at least one.
    """

    name: str
    unlike: Mapping[str, str]


# The program's own verbs (CLI-10); the template has none.
OWN: tuple[OwnVerb, ...] = ()

# Words that are never a verb, with the verbs that do their work (CLI-10, the table of
# forbidden words); a row of the table is a row here.
_FORBIDDEN_ROWS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("ls", "list", "vdir", "filter"), ("dir",)),
    (("show", "get", "cat", "view", "display", "info", "inspect", "open", "preview"), ("type",)),
    (("create", "add", "make", "generate", "register", "bill", "invoice", "schedule"), ("new",)),
    (("note", "comment", "annotate"), ("new", "edit")),
    (("update", "modify", "change", "alter", "patch"), ("edit",)),
    (("rm", "remove", "delete", "unregister", "trash", "erase", "destroy"), ("del",)),
    (("duplicate", "clone"), ("copy",)),
    (("transfer", "relocate"), ("move", "send")),
    (("rename",), ("ren",)),
    (("search", "query", "locate", "grep"), ("find",)),
    (("config", "configure", "setup"), ("set",)),
    (("reset",), ("set", "revert")),
    (
        ("start", "execute", "exec", "invoke", "launch", "trigger", "queue", "enqueue", "batch"),
        ("run",),
    ),
    (("cancel", "abort", "kill", "halt", "terminate"), ("stop",)),
    (("resume", "continue", "restart", "rerun"), ("cont", "retry", "unhold")),
    (("pause", "unpause", "release"), ("hold", "unhold")),
    (("enable", "disable", "activate", "deactivate"), ("unhold", "hold", "reinstate", "suspend")),
    (("recover", "unerase"), ("undelete",)),
    (("wipe", "shred", "empty", "clear"), ("expunge", "del")),
    (("combine", "join", "consolidate"), ("merge",)),
    (("match",), ("collate",)),
    (("rebuild", "index"), ("reindex",)),
    (("refresh", "regenerate", "reload"), ("reindex", "render", "compute")),
    (("calculate", "recalculate", "recompute", "aggregate"), ("compute",)),
    (("total", "tally", "measure"), ("sum", "count", "average")),
    (("bulk-edit",), ("replace",)),
    (
        ("protect", "unprotect", "lock", "unlock", "freeze", "thaw", "seal", "unseal"),
        ("guard", "unguard"),
    ),
    (("hide", "unhide", "retire", "unarchive", "recall", "shelve"), ("archive", "retrieve")),
    (("rollback",), ("revert",)),
    (("checkpoint", "snapshot"), ("backup",)),
    (("share", "unshare", "allow", "permit", "authorize"), ("grant", "revoke")),
    (("block", "unblock", "ban", "unban"), ("suspend", "reinstate")),
    (("confirm", "accept", "deny", "decline", "refuse"), ("approve", "reject")),
    (("request",), ("submit",)),
    (("complete", "finish"), ("close",)),
    (("deploy", "unlist"), ("publish", "unpublish")),
    (
        ("follow", "unfollow", "watch", "unwatch", "mute", "unmute"),
        ("subscribe", "unsubscribe", "monitor"),
    ),
    (("notify", "message", "mail", "email", "forward", "broadcast", "announce"), ("send", "wall")),
    (("sync", "mirror"), ("synchronize",)),
    (
        ("upload", "download", "load", "save", "fetch", "pull", "push", "receive"),
        ("import", "export"),
    ),
    (("attach", "detach", "bind", "unbind"), ("link", "unlink", "connect", "disconnect")),
    (("diff",), ("compare",)),
    (
        ("zip", "unzip", "pack", "unpack", "gzip", "decompress", "deflate", "inflate"),
        ("compress", "expand"),
    ),
    (
        ("encode", "decode", "transcode", "transform", "format", "build", "compile", "report"),
        ("convert", "render"),
    ),
    (("resize",), ("scale",)),
    (("turn",), ("rotate",)),
    (("cut",), ("crop", "trim", "split")),
    (("validate", "lint", "test", "analyze", "fix", "heal"), ("check", "repair")),
    (
        ("optimize", "vacuum", "defrag", "squeeze", "shrink", "tidy", "clean", "cleanup"),
        ("compact", "purge", "expunge"),
    ),
    (
        ("sort", "order", "reorder", "arrange", "randomize", "exchange"),
        ("renum", "swap", "shuffle", "move"),
    ),
    (("group", "label", "categorize"), ("tag", "classify", "move")),
    (("mark", "unmark"), ("flag", "unflag")),
    (("chart", "graph", "draw"), ("plot",)),
    (("speak",), ("say",)),
    (("capture",), ("record", "scan")),
    (("detect", "probe"), ("discover", "ping")),
    (("book", "reserve", "allot", "free"), ("allocate", "deallocate")),
    (("settle",), ("reconcile", "close")),
    (("claim", "delegate"), ("assign",)),
    (("mask", "censor", "scrub", "pseudonymize"), ("redact", "anonymize")),
    (("extend",), ("renew",)),
    (("postpone", "delay", "snooze", "reschedule"), ("defer",)),
    (("prioritize", "renice"), ("nice",)),
    (("top",), ("monitor",)),
)  # fmt: skip
FORBIDDEN: Mapping[str, tuple[str, ...]] = {
    word: verbs for words, verbs in _FORBIDDEN_ROWS for word in words
}


def refused(verbs: Iterable[str]) -> list[str]:
    """The verbs a command may not take: a forbidden word, or none of CLI-04 or `OWN`."""
    own = {verb.name for verb in OWN}
    return sorted(
        {
            verb
            for verb in verbs
            if verb in FORBIDDEN or verb not in FIXED | FOR_ADDED_FUNCTIONS | own
        }
    )
