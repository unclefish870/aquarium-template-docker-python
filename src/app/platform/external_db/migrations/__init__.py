"""Alembic's environment and the revisions of the external database (DAT-13).

`env.py` runs the revisions on the connection the program hands over; `versions/` holds them,
`0001`, `0002`, … in the order they were made. Alembic loads both files itself.
"""
