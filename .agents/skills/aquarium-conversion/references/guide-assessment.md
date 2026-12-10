# Assessing an existing program: suitability, reading, inventory

How the agent gets to know a program it did not write, decides whether it fits (CNV-11) and writes
`records/conversion/inventory.md` (CNV-02). The rules are in [rules-conversion.md](rules-conversion.md); this is the
way to apply them.

## 1. Where the program lies

| What the user brings | Where it goes for reading |
| --- | --- |
| a local repository or folder | way B: a copy in `inbox/<program>/`; way A: read in place, or a clone in `inbox/<program>/` while the conversation is still in the fresh copy |
| a URL of a repository | `git clone -- <url> inbox/<program>` |
| an archive, a download, loose files | unpacked into `inbox/<program>/`; never started on the host |
| screenshots, manuals, exports, sample data | `inbox/`, each listed in `records/inbox-index.md` (PLN-15) |

`inbox/` is ignored by Git and never in the image. The program there is the reference: the agent reads it and records
its behavior, it never edits it.

## 2. Reading in four passes

Read from the outside in, and write down only what was seen. Unknown is written as "not determined", never guessed.

1. **The map, without contents.** Every file and folder, without `node_modules`, `.git`, `dist`, `build`,
   `__pycache__`, `.venv`, `vendor`, `coverage`:

   ```bash
   find inbox/<program> -type f -not -path '*/node_modules/*' -not -path '*/.git/*' -not -path '*/dist/*' \
     -not -path '*/build/*' -not -path '*/__pycache__/*' -not -path '*/.venv/*' -not -path '*/vendor/*' | sort
   ```

   From names alone: the languages (`pyproject.toml`, `requirements*.txt`, `package.json`, `go.mod`, `Cargo.toml`,
   `pom.xml`, `composer.json`, `Gemfile`, `*.csproj`), the frameworks (`manage.py`, `next.config.*`, `vite.config.*`,
   `angular.json`), the structure (folders per feature or per kind: `models/`, `views/`, `services/`, or one flat
   `src/`), the data (`migrations/`, `alembic/`, `prisma/`, `*.sql`, `*.db`).
2. **The anchor files, in full.** Manifests and lock files (the dependency part), `README`, `Dockerfile`, Compose
   files, CI workflows, hooks, `.gitignore`, lint and format configuration, `.env.example`, the entry points, the
   largest route or controller files, the schema and model files. The README may be outdated: compare it with the code
   and note each difference.
3. **Samples per folder kind.** Two or three typical files per kind (views, services, components, jobs, tests,
   migrations): naming, error handling, how data is read and written, how the interface talks to the server.
4. **The summary** before writing: stack, structure, entry points, every function the program offers, data and where
   it lives, integrations, what remains unclear.

**Size decides the depth.** Up to about 200 files every anchor file and two to three samples per kind; above that the
critical paths first (manifest, entry points, schema, the main routes) and one sample per kind. A partly read program
says so in the inventory: "sampled 120 of 640 files; not read: …". The functions are listed completely all the same:
routes, commands, menu entries and jobs are found by search, not by reading every file.

**Never read a secret.** `.env`, `*.pem`, `*.key`, `*.p12`, `credentials*`, `secrets*`, files in `certs/` or `keys/`
are noted by name and kind only. Whether one is tracked by Git matters (CNV-07):

```bash
git -C inbox/<program> ls-files | grep -E '(^|/)\.env($|\.)|\.pem$|\.key$|\.p12$|credentials|secrets'
```

## 3. The suitability check (CNV-11)

| Constraint | Look for | Does not fit when |
| --- | --- | --- |
| Python program in a Linux container | what the program does at its core: data, files, network, computation | it is a kernel driver, a system service of the host, or binaries that run only on Windows or macOS |
| CPU only (CTR-09) | CUDA, ROCm, Metal, `torch` with GPU builds, GPU-only models | the work cannot be done on a CPU in useful time |
| non-root, read-only program files (CTR-07, SEC-10) | writes next to its own code, needs of root, devices, privileged mode | it needs root, a privileged container or raw devices to do its job |
| web interface, CLI and HTTP API (UI-01) | how users work with it today | its whole value lies in a native desktop or mobile experience that a web interface cannot give |
| licenses (LIC-02, PRI-08) | the program's license, its dependencies' licenses | a part it cannot do without is unlicensed or of a class LIC-02 forbids, and no replacement exists |

Writes next to its code, a missing web interface, a native desktop interface that a web interface can replace, or
another language are no reason to decline: they are deviations the rebuild removes. When in doubt, test the one
question in the playground before deciding (PLN-20, with consent), and write the evidence into the inventory.

The answer to the user is short and honest: "This program fits Aquarium: …" or "Aquarium is the wrong template for
this program, because …", with the concrete reasons. A verdict of "not suitable" ends the conversion; nothing else is
started.

## 4. Origin and stack proximity

**Origin tool.** Only what the repository shows: a `.replit` or `replit.nix` file, a `.bolt/` folder, a
`lovable-tagger` dependency, a README or first commit that names the builder, generated-by comments. Nothing found:
"hand-written or not determinable". No percentages, no guessing from style, no detection code.

**Proximity**, which decides the rebuild spectrum:

| Part | Close | Further | Far |
| --- | --- | --- | --- |
| backend | Python in modules with separated domain logic: adapted into Aquarium modules | Python without structure: the domain logic is extracted and rebuilt in modules | another language or system: rebuilt in Python from its observed behavior |
| frontend | built on Tabler: moved onto the template's components and `ui.json` | another web interface: rebuilt with Vue, BootstrapVueNext and Tabler's Sass | no web interface: a new one, designed in the design phase (PLN-16) |

## 5. The seven pitfalls

Each is checked in every conversion, whatever the origin; every hit goes into the inventory with file and line, and
into the deviation report with its fix. The searches are starting points, not proof: read each hit.

| # | Pitfall | What to read after the search |
| --- | --- | --- |
| 1 | secrets in variables the browser sees | every hit: is the value a secret? It moves to the server (SEC-05) |
| 2 | server keys in client code | every hit: which service, which rights the key has |
| 3 | mixed lock files or package managers | which one the program really uses; both go, `uv.lock` and `frontend/package-lock.json` replace them |
| 4 | fixed ports, hosts, absolute paths, writes into the code folder | also every file the program writes next to its own code (`__file__`, `os.getcwd()`) |
| 5 | missing protection | each route and handler: who may call it, and is it checked on the server? |
| 6 | the browser talks to the database or a service directly; business state in the browser | what the browser keeps that belongs to the program |
| 7 | CDN scripts, remote fonts, inline code | also inline `<script>` and `<style>` blocks in the HTML |

```bash
P=inbox/<program>; X='--exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist'
grep -rnE $X '(VITE|NEXT_PUBLIC|REACT_APP|NUXT_PUBLIC)_[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD)' "$P"     # 1
grep -rnE $X 'service_role|serviceAccount|firebase-admin|sk_live_|AKIA[0-9A-Z]{16}' "$P"                # 2
find "$P" -maxdepth 3 \( -name package-lock.json -o -name yarn.lock -o -name pnpm-lock.yaml \
  -o -name bun.lockb -o -name poetry.lock -o -name Pipfile.lock -o -name 'requirements*.txt' \) -print   # 3
grep -rnE $X 'localhost:[0-9]+|127\.0\.0\.1|0\.0\.0\.0:|/home/|/Users/|[A-Z]:\\' "$P"                 # 4
grep -rnE $X 'ALLOWED_HOSTS *= *\[.\*.\]|verify *= *False|csrf_exempt|allow_origins=\[.\*.\]' "$P"     # 5
grep -rnE $X 'createClient\(|supabase\.from\(|firestore|localStorage\.setItem|indexedDB' "$P"          # 6
grep -rnE $X '<script[^>]+src="https?://|fonts\.googleapis|cdn\.jsdelivr|unpkg\.com|cdnjs' "$P"        # 7
```

**Secrets** in files and history, with the gitleaks of the dev container, the values redacted:

```bash
scripts/dev gitleaks dir --redact --no-banner inbox/<program>
scripts/dev gitleaks git --redact --no-banner inbox/<program>      # when it has a history
```

A hit is recorded by place and kind ("an API key of the payment service in `src/config.ts`, commit `a1b2c3d`"),
never by value. A secret in a history that was ever pushed is told to the user at once: it must be revoked or changed
where it was issued (CNV-07).

## 6. Running the old program

Running shows what reading misses: messages, defaults, the real screens. It is optional and needs the user's consent
each time before plan approval (CNV-02).

- **Where:** in a throwaway container from the official image of its language, the program folder mounted read-only
  or copied in, or in the playground for Python (PLN-20). Never on the host, never with the user's real secrets, never
  against the only copy of real data.
- **Installing:** its dependencies inside that container only, by PRI-15: the ladder first, then the user's consent.
- **Afterward:** the container is removed; nothing of it stays in the project except the records and screenshots.

## 7. Screens

Every screen of an existing interface is captured into `records/conversion/screens/` before anything is rebuilt: the
reference for the look (CNV-05).

- **Name each file as its rebuilt view will be named** (`invoices.png`, `invoice-detail.png`): `scripts/convert
  screens` pairs old and new by file name.
- One state per file; a screen with important states gets one file each (`invoices-empty.png`,
  `invoices-error.png`).
- Same width as the rebuilt screenshots will have, light theme, no personal data on screen (sample data or blurred).
- Is the old program not runnable: ask the user for screenshots into `inbox/`, and rename them.
- A program without a web interface has no screens; its CLI output or windows are described in words instead.

## 8. Dependencies and licenses

From the manifests and lock files: every direct dependency with version and license; bundled or called programs
(`subprocess`, shell scripts, binaries in the repository) with theirs. The license comes from the package metadata, the
`LICENSE` file of the source, or the registry page; not found: "unclear", and the agent advises against publishing
until it is resolved (PRI-08). Copyleft classes are marked for the decision of CNV-08 and LIC-02. The program's own license and every
copyright line in it are recorded as they are.

## 9. Writing the inventory

- One fact per line with where it was seen: `[seen in: app/routes/orders.py]`.
- Sections 1 to 3 have no placeholder left when the inventory is done; `scripts/convert check` refuses otherwise. A
  section that does not apply says so ("no Git history: loose files").
- The functions are the heart of it: every route, command, menu entry, job, import and export, notification, and the
  behavior found only in the code (a default, a rounding, a silent retry). They feed the deviation report.
- Written in the working language; never a secret value; personal data from screenshots or samples removed.
- The inventory changes when something new turns up later; the deviation report follows it.
