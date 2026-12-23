# ADR 0017: What a user signs in with elsewhere stays theirs alone

Status: accepted · Decided by: agent · Related: SEC-05, UI-20, BLK-02, DAT-03

## Context

A program that fetches a user's own messages or photos signs in at the other service as this user. The connections of
Aquarium Core know one secret per service, set by an administrator and used for everybody. Without a place of their own,
each program would build a table, a page and its rules for the users' passwords again.

## Decision

The building block `user-secrets` keeps them, in a module `vault` of its own. A program names what it asks its users for
in `vault.needs`; every user stores, replaces and removes their own value on the page "My access data" or with
`edit user-secret`. Nobody lists or changes the entries of another user, an administrator neither; only the terminal,
which has no user of its own, names one. A module opens an entry only for the user its function runs for
(`SecretVault.open(requester, name)`), and the secret is sealed for this user and this entry.

The block is kept by need: when a function of the plan signs in somewhere as the user.

## Why

A password at another service opens more than this program, so it belongs to one person. When the vault takes the
requester instead of a name, a module cannot open the wrong entry by mistake. The needs are fixed in the program, so the
page can say what each value is for, and nobody collects passwords the program never uses.

## Rejected alternatives

- Extend the connections by a user: an administrator's page and the users' own would share one table and one set of
  rights, and every caller of a connection would have to tell the two apart.
- Free names a user invents: no function would know them, and the page could not say what they are for.
- Let administrators see or set the entries of others: two people would know each password.
- Keep the table with the accounts module: it would stay in programs that never sign in for a user.

## Consequences

A service over HTTP needs both: the address as a connection without sign-in, the secret from the vault. The terminal
cannot run a function that needs such an entry. After a restore without the key that signs the logins, every user stores
their entries again.
