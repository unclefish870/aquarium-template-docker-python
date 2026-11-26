"""The gateways: the only ways to data outside the program (ARC-14).

- `file_gateway/`: the working files on `/data` and in the external paths (DAT-01);
- `relational_gateway/`: the program's own external database through SQLAlchemy (DAT-13).

Each data world outside has exactly one gateway; a new target comes as an adapter behind it, never
as a way around it. The program's own state never passes through a gateway.
"""
