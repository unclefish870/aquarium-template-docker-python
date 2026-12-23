# Secrets

Passwords, tokens, keys and URLs with credentials: where each kind comes from, where it is kept, how it stays out of
everything that gets shared. The binding rules are SEC-05, SEC-06, SEC-09 and LOG-11.

## 1. Which kind is it?

| The secret | Kind | Section |
| --- | --- | --- |
| the agent needs it for its work (a test database, a registry, a service's sandbox) | the agent's | §6 |
| the program needs it and the user gives it once (a service's API key, the backup password) | a Docker secret | §2 |
| a person sets it in the app, or the program makes it (a connection's token set in the app, a TOTP secret) | sealed in the database | §3 |
| a person types it for one command (a new password, a token for an import) | a secret argument | §4 |

A value that is not secret (a host name, a port, a user name of a database) is a setting or a variable of `.env`, and
must not look like a secret there (`tests/structure/test_environment.py` refuses names with `PASS`, `SECRET`, `TOKEN`,
`KEY` and values that look like one).

## 2. A Docker secret the program reads

The program reads a secret by its lowercase name from `/run/secrets/<name>`, or from the file named in `<NAME>_FILE`;
the variable `<NAME>` is only a fallback that logs `secret_from_environment`. `SecretsReader.read` registers every value
it returns for the log's mask.

1. **First look whether it exists.** The token of a service the program calls is the secret of its connection
   (UI-20): the Docker secret `connection_<name>` or the secret an administrator sets in the
   app, used by `caller_of` (`aquarium-backend`); the module adds nothing. Notifications have `notification_urls`, the
   backups `backup_password` and `backup_signing_key`, the web `web_secret_key`.
2. **A secret of its own** is named after what it opens, lowercase with underscores, and read where `wiring.py`
   wires the adapter, as `bootstrap.py` reads `notification_urls` for Aquarium Core; the adapter gets the value or a function that reads it when needed:

   ```python
   TheAdapter(..., secret=lambda: parts.secrets.read("the_secret_name"))
   ```

   It opens something outside the program's own protections; encrypting the program's data has its ways already
   (`Sealer`, the backup's encryption), and a key of a module's own for that is refused (§3).

   `variable_allowed=True` only where SEC-05 makes the variable an equal way (the external database's password).
3. **Without the secret** (`None`), the feature it opens is off and says so: a status line or an error with a message
   key that names the secret, never a built-in default, never a crash at start.
4. **Document it** as a row of the table in `docs/configuration.md`, "Secrets": the name and what it is used for, with
   what happens when it is lost. `docs/installation.md`, "Secrets with Docker Compose", already shows how a user mounts
   any secret.
5. **Test it** with a reader of its own over a temporary folder, never with the real one:

   ```python
   def test_without_the_token_the_upload_is_off(tmp_path: Path) -> None:
       secrets = SecretsReader(tmp_path, {}, SecretRegistry())
       ...
   ```

## 3. A secret kept in the database

What a user signs in with at another service has its place already, the block `user-secrets` (§9). Every other secret the
program must keep (set in the app, or made by it) is sealed with the platform's `Sealer`: AES-256-GCM under a key
derived from the program's secret key for one purpose, bound to an owner as associated data, so that a sealed value
copied to another row or purpose does not open.

1. **One purpose per kind of secret**, wired once in `wiring.py`: `parts.sealer("photo-service")`. The purpose is a
   fixed name, never data.
2. **The owner is the record it belongs to:** for the account the program has at the photo service,
   `f"photo_account:{name}"`. Choose what does not change while the secret
   lives; a renamed record seals its secret again.
3. **The column is a `BinaryField`** (`sealed_token`), nullable when the secret is optional. Nothing else of the row is
   secret, so lists and exports read the row without opening it.
4. **Seal on store, open on use**, in the adapter, as `DjangoConnectionStore` does:

   ```python
   def token(self, name: str) -> str | None:
       row = _model("PhotoAccount").objects.filter(name=name).first()
       if row is None or row.sealed_token is None:
           return None
       token = self._sealer.open(bytes(row.sealed_token), f"photo_account:{name}")
       if token is None:
           logger.warning(Event.PHOTO_TOKEN_UNREADABLE, extra={"account": name})
           return None
       self._register(token)
       return token
   ```

   `open` returns `None` after a restore without the secret key (`web.backup_key` off); the caller treats the secret
   as absent, logs its own event and the user sets it again. `self._register` is `parts.mask`, handed in by
   `wiring.py`, so that the log masks the value from now on.
5. **Never** a cipher of the module's own (Fernet, `AESGCM` directly): a structural test keeps symmetric encryption in
   `app.platform.sealed` and the backup's encryption.
6. **A secret the program only compares** (a recovery code, a token it handed out) is not sealed but hashed: SHA-256 of
   a random value of full length is enough; a password goes through Django's hashers. The value is shown once and never
   again.

## 4. A secret typed for one command

- **An argument of the kind `Kind.SECRET`**: the CLI asks for it without echo, twice, or reads one line of standard
  input; it never stands on the command line, where the shell's history and the process list would keep it.
- **In the API** it travels only in the body of a `POST`, never in the URL or a `GET`; the answer never holds it.
- **In the audit** it is masked by the entry point; the use case never logs it and never returns it in its result.
- **A command with a secret argument is never schedulable** (DAT-16) and is usually `reauthenticate` when it changes
  how someone signs in.

## 5. Logs, errors and results

- **The log masks registered values** (`SecretFilter` over the `SecretRegistry`), also in a traceback a library
  formatted. That is the last line of defense: the code still never puts a secret into a log line, an event field, an
  error's values or a result.
- **A URL with credentials** is logged with its scheme, host and port only (LOG-11); an error of a service names its
  kind, never the request with its headers.
- **An error of the program** names its ID and a message from i18n; the API answers that, never a traceback.
- **Never generate tokens with `random` or `uuid4`**: `secrets.token_urlsafe(32)`. Compare secrets in constant time
  (`hmac.compare_digest`, or the program's `code_matches` for codes).

## 6. The agent's own secrets: `.secrets/`

1. Create the folder only when needed: `mkdir -m 700 .secrets` in the project root; each file `chmod 600`.
2. It is ignored by Git and by the image's build (the template brings the entries; the gate checks `git check-ignore`).
   The dev container does not see it (`compose.dev.yaml` covers it with an empty folder), so code that runs there never
   reads the agent's secrets; a local Compose test may mount one as a Docker secret.
3. Tell the user, in the step report, what is stored there and what for, without the value.
4. Code, docs and `records/` refer to the path, never to the value.
5. At the end, FIN-08 goes through every entry with the user: keep, move to a password manager, or delete.

## 7. Secrets in tests

- **Never a real secret.** A test makes its own: `"test-token-" + "0" * 24`.
- **A value that looks like a secret** (a PEM header, a key of a known service's form) is put together from parts in
  the test, so that gitleaks has nothing to find and needs no exception:

  ```python
  PEM = "-----BEGIN " + "PRIVATE KEY-----\n" + body + "\n-----END " + "PRIVATE KEY-----\n"
  ```

- **Test the mask:** a test that the value reaches neither the log (`caplog`) nor the output nor the audit, as the
  external database's tests do.

## 8. A secret leaked

A secret in a commit, a log that left the machine, a screenshot or an issue is burned, whether or not anybody saw it.

1. **Tell the user at once**, with where it is and since when; stop pushing.
2. **Replace it at its source** (rotate): a new token at the service, a new password, a new key. Only that makes the old
   one worthless; removing it from the history does not.
3. **Then the history:** if the commit is not pushed, the user may amend or reset it. If it is pushed, rewriting history
   is the user's decision, with what it costs other clones; the agent never force-pushes (AUT-08).
4. **Record it** in `records/decisions.md` with what was replaced, without the value.

## 9. What a user signs in with elsewhere

With the block `user-secrets` every user stores their own password, token or key for a service; the program uses it only
in functions that run for this user (SEC-05). Keep the block when a function signs in as the user, for example to fetch
their own messages; a sign-in all users share is a connection (UI-20).

1. **The need** in `config/backend/app_config.yaml`, `login: true` when a login name goes with the secret:

   ```yaml
   vault:
     needs:
       webmail: {login: true}
       photo_service: {}
   ```

2. **Its texts** in every UI language, `user_secrets.name.<need>` (what the user knows it as) and
   `user_secrets.purpose.<need>` (what the program does with it, in one sentence); the start refuses a need without them.
3. **Open it where it is used**, in the use case, with the requester; the module declares a port for it and `wiring.py`
   hands in `parts.vault`:

   ```python
   def __call__(self, *, requester: Requester) -> MessageList:
       access = self._vault.open(requester, "webmail")      # the requester's own entry, or an error that says so
       return self._mailbox.messages(access.login, access.secret)
   ```

   Without a usable entry `open` raises `user_secret_missing`, and its message leads the user to the page. The terminal
   has no entry of its own. A job runs for the user who started it. A schedule acts for no user, so a command that opens
   an entry (`requester=True`) is never `schedulable` (DAT-16).
4. **A service over HTTP** is still a need of `connections.needs`, with `auth: [none]`: the administrator sets the
   address, the user the secret. The adapter signs the call in with a copy of the connection's values:

   ```python
   shared = parts.connections.reach("webmail", need="webmail")
   caller_of(replace(shared, auth="basic", secret=f"{access.login}:{access.secret}"))
   ```

5. **Never** keep the opened secret in a field, a cache, a job's input or a result: open it again at the next use, so that
   a replaced or removed entry applies at once.
