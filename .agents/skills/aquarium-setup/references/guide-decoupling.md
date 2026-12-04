# Guide: decoupling the toolchain and the images

After the setup step the project builds without the Aquarium repositories: its archived files live in its own Git
repository or its own release, and its base images in its own registry or as files on its machines. How that looks in
each Git variant, what `scripts/setup apply` already did, and what needs the user's permission. The binding rules are
SET-07 and SET-08 in [rules-setup-milestone.md](rules-setup-milestone.md); the size zones are REL-03 in `aquarium-release`.

## 1. What is decoupled

| Part | Before the setup | After the setup |
| --- | --- | --- |
| packages (PyPI, npm, Debian snapshot) and tools with a dependable source | from their sources by checksum | the same; nothing to do (CTR-05) |
| archived files (the Playwright browser, the packages Aquarium provides itself, their licenses) | from the attachments of the Aquarium release | in the project's Git, or its own release `toolchain-<date>` (SET-07) |
| base image and uv | the Aquarium copies, same digests | the project's registry, or one `.tar` per image and architecture in `toolchain/images/` (SET-08) |
| `[toolchain] repository` in `targets.toml` | the template's | the project's `<owner>/<repo>`, or `local/<name>` for local only |

The digests never change: decoupling moves copies, not versions, so the image is the same before and after.

## 2. By variant

| | Local only | Local first, until the upload | Full GitHub |
| --- | --- | --- | --- |
| `[toolchain] images` | `local` | `local` | `registry` |
| image mirrors in `targets.toml` | unchanged | unchanged until the upload | `ghcr.io/<owner>/<repo>/debian`, `…/uv` (and `…/postgres` with `external-db`) |
| the images themselves | `.tar` files on each machine, never in Git | the same | copied into the registry by `scripts/mirror_images --confirm`, with permission |
| archived files | all of them in Git | all of them in Git | the small zone (each below 50 MiB, all below 100 MiB) in Git; the rest in the project's release by `scripts/update_toolchain upload --confirm`, with permission |
| done by `apply` | everything, including `scripts/mirror_images --save` on the host | the same | the entries and `.gitignore`; the copies wait for permission |

`apply` removes the template's `release` from every entry and writes the lines into `.gitignore` that let exactly the
archived files kept in Git through; the rest of `toolchain/` stays ignored. Those files are added to the setup commit
by name (`git add toolchain/<folder>/<file>`).

## 3. The images as files (local only, local first)

```bash
scripts/mirror_images --save     # once per machine: every image for every architecture into toolchain/images/
scripts/mirror_images --load     # loads them into Docker and unpacks the layouts; scripts/update_toolchain fetch does it
```

`scripts/setup apply` on the host runs `--save` itself. Run it by hand when `apply` ran inside the dev container (it
has no Docker), on every further machine of the project, and after a new base image or uv. It pulls the images by
digest from their original sources, so it needs the network once; the build afterward takes them from the files. The
`.tar` files never go into Git: they are large, and the digest in `targets.toml` already pins them.

A missing or different file stops the build with `run scripts/mirror_images --save`: that is the fix, not a change of
`[toolchain] images`.

## 4. Full GitHub: the two uploads

Both write to GitHub and need the user's go within `permissions` (GIT-10, W4). Ask once, naming what goes where:

```bash
gh auth refresh -s write:packages          # the token needs it for ghcr.io
scripts/mirror_images                      # shows what --confirm would copy
scripts/mirror_images --confirm            # copies base image and uv into ghcr.io/<owner>/<repo>/…, checks each digest
scripts/update_toolchain upload            # shows the release and its files
scripts/update_toolchain upload --confirm  # creates toolchain-<date> in the project's repository and enters it
```

The upload is a draft until every file matches its name, size and SHA-256; an interrupted upload continues on the next
call. After it, the entries carry the project's release again, and the change is committed. Until the upload the
archived files outside Git exist only on this machine: another machine cannot build yet. Say so in "Current state"
when the user postpones the permission.

## 5. Local first: the upload at the end

Until the closing milestone local first works like local only. At the upload (FIN-10) `scripts/mirror_images --confirm`
points the mirrors at the project's registry and sets `images = "registry"`, and the archived files outside the small
zone move into the project's release. A file above 100 MiB in the history rules out uploading the full history; the
fresh start of FIN-10 is then offered. This is `aquarium-closing`'s part; the setup only prepares it.

## 6. Later

- **New Aquarium entries:** a standards update offers newer toolchain entries; taking them over is the user's decision
  (REL-02, `aquarium-release`).
- **A new archived file** (a tool without a dependable source): `scripts/update_toolchain add`, then it goes the same
  way as above (`aquarium-stack`).
- **No Git LFS:** GitHub templates do not carry it, and the size zones make it unnecessary.
