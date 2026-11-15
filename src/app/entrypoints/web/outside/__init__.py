"""The second door of the API, for accesses from outside (UI-18, block `external-access`).

`door.py` signs a call in by its bearer token; `validator.py` holds django-oauth-toolkit's checks
at `/o/token/`, which the toolkit imports by its name once Django is set up.
"""
