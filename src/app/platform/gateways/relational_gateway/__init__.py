"""The relational database gateway (DAT-13): the program's own external database through SQLAlchemy.

`connection.py` holds the pool of this process and the transactions, `health.py` the probe of
`health`, `model.py` the declarative base of the modules' tables. Nothing here imports SQLAlchemy
when it is loaded: a program without an external database never loads it.
"""
