"""What the program's own modules keep: a file of the project, not of Aquarium Core (QUA-14).

test_internal_stores.py adds these to its lists (DAT-17): each table of a module of the project
is in `PROJECT_STORES` with its bound, its clean-up and the file in `src/app` that calls it
(`wiring.py`), or in `PROJECT_FIXED` with why its size is fixed. test_cache.py adds
`PROJECT_CACHES` to its directory of the caches (DAT-18), for a module that keeps a kind of data in
Halo. For example:

    PROJECT_STORES = (
        Store(
            "reminders sent for invoices",
            ("invoice_reminder",),
            ("setting:invoices.reminders_keep_days",),
            ("app.modules.invoices.adapters.django_reminders:DjangoReminderStore.forget",),
            "wiring.py",
        ),
    )
    PROJECT_FIXED = {"invoice": "one row per invoice a user entered, until `del invoice`"}
"""

from stores import Store

# The tables and other stores of the project's modules with a bound and a clean-up.
PROJECT_STORES: tuple[Store, ...] = (
    # aquarium:begin block example
    Store(
        "requests of the example module that waited for a decision",
        ("pending_approval",),
        ("constant:app.modules.example.domain.pending_approval:ENDED_KEEP",),
        ("app.modules.example.adapters.django_approvals:DjangoApprovalStore.forget_ended",),
        "wiring.py",
    ),
    # aquarium:end block example
)
# The tables of the project's modules of a size the user decides, by why.
PROJECT_FIXED: dict[str, str] = {
    # aquarium:begin block example
    "exclude_pattern": "one row per exclusion a user entered",
    "file_fingerprint": "one row per file an administrator uploaded; the file is never replaced",
    # aquarium:end block example
}
# Halo 1 of the project's modules: (the version that keeps it current, or `None`, the start of
# its key) -> what it holds.
PROJECT_CACHES: dict[tuple[str | None, str], str] = {}
# aquarium:begin part rack-cache
# Halo 2 of the project's modules: the files that reach it -> what they keep there; read by
# test_rack_cache.py.
PROJECT_RACK: dict[str, str] = {}
# aquarium:end part rack-cache
