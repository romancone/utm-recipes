# Release a base image

A release publishes one VM archive for one Debian base revision: Debian is the only base the catalog offers as a download. An Ubuntu base is built by each user with `utm-cli build`, and the catalog never offers a release of it, whatever exists under its name. A macOS base is never released: it is built on each owner's Mac. The archive is built and tested on an Apple Silicon Mac by a person logged in to it. GitHub Actions repeats the portable checks and deploys the download page; the release itself does not depend on it.

Do not register the build Mac as a self-hosted runner: this repository is public, and a pull request could then run code on it. Build only reviewed commits.

**Approval.** Preparation, tests and updates to the review branches need no approval. Ask the maintainer once for what is left, in one message that names the pull request revisions, the tag, the commit it will point to and the SHA-256 of both files. One reply can approve the merges and the release. After that, go from the merge to the checked public release without asking again, and stop only if a check fails or a revision or file differs from what was approved.

**Before and after the first official release.** Until the maintainer declares the first official release, every release here is a development release: its recipe may still change, and moving its tag or replacing or removing it or its assets needs the maintainer's explicit approval. From the first official release on, never move a release tag and never replace an asset; changed bytes get a new revision. [Contributing](../CONTRIBUTING.md#revision-integrity) describes the same two phases for the recipes.

The tag is the name of the base: `<os>-<release>-<arch>-<revision>`.

```bash
TAG=debian-13-arm64-r1
OUT=~/utm-bases/$TAG
```

## 1. Build from a clean, recorded state

Use a `utm-cli` that was built from a clean commit: `utm-cli version` prints that commit and says whether the checkout was clean. To build it yourself, keep the build folder outside the checkout: `swift build -c release --scratch-path <folder outside the checkout> --manifest-cache none`.

Build from the commit with the reviewed recipe, as in [Build a Linux base](build.md):

```bash
utm-cli build --base "$TAG" --catalog-commit <commit> --output "$OUT"
```

The public manifest `$TAG.manifest.json` is written only when the builder and the recipe both come from recorded, clean commits. It records the recipe commit; that commit must stay in the history, so merge with a merge commit, not a squash or rebase. The full report `$TAG.build.json` stays on the Mac.

## 2. Verify

```bash
utm-cli verify linux --archive "$OUT/$TAG-utm.zip" --manifest "$OUT/$TAG.manifest.json" --sealed "$OUT/$TAG.utm" \
  --base "$TAG" --catalog-commit <commit>
```

It checks the archive before extraction, keeps one template that never starts and tests clones of it with fresh identities. This does not run Compose or inference. For those, make one more VM from the build and follow the application guide: its last check must show `Virtio-GPU Venus` and every layer offloaded, and the answer must be useful. Test Ubuntu and Debian each on its own; a result for one says nothing about the other.

## 3. Record

1. Write the evidence, with the archive's digests and the exact versions, to `docs/results/<tag>.md`, add its record to `docs/results/tested.toml` and commit. The record must name `archive_sha256` and `builder_commit` of exactly the archive you publish, as its manifest has them: without both, or with the values of another build, the site offers the download and does not call it tested.
2. Put the two files to publish in one new folder. Nothing else is published.

```bash
mkdir "$OUT/release"
cp "$OUT/$TAG-utm.zip" "$OUT/$TAG.manifest.json" "$OUT/release/"
```

3. Check them against the commit that will be tagged, in a clean checkout:

```bash
python3 catalog/test_catalog.py
python3 catalog/catalog.py site "$OUT/page" --assets "$OUT/release"
```

The last command must say `index.html with 1 download` and end without an error. It hashes the archive and compares it and the manifest with the pins of this checkout; with `--assets`, a release that does not match is an error. `$OUT/page/index.html` is the first page as it will be published.

The public manifest holds exactly ten values: `os`, `release`, `arch`, `revision`, `built_utc`, `sha256` (of the ZIP), `recipe.commit`, `recipe.cloud_init_sha256`, `builder.commit` and one source digest, `recipe.source_sha256` for Ubuntu or `recipe.source_sha512` for Debian. The four first fields, joined with `-`, are the tag.

## 4. Tag and publish

In a clean checkout of the reviewed commit on `main`. `gh auth status` must show the account that owns the release.

```bash
git tag "$TAG" && git push origin "refs/tags/$TAG"
git ls-remote origin "refs/tags/$TAG"
gh release create "$TAG" --repo romancone/utm-recipes --verify-tag --draft --title "$TAG" \
  --notes-file "$OUT/notes.md" \
  "$OUT/release/$TAG-utm.zip" "$OUT/release/$TAG.manifest.json"
```

`$OUT/notes.md` holds the release notes. Write them first: what the image is, the statement that it is not an official Debian image, the SHA-256 of both files, and the link to the page of [sources and notices](#sources-and-notices) at the tagged commit, `https://github.com/romancone/utm-recipes/blob/<commit>/docs/sources/$TAG.md`.

`git ls-remote` must print the reviewed commit. A draft is not public. Download both files again and compare each with the local file and with the digest GitHub reports for it:

```bash
gh release download "$TAG" --repo romancone/utm-recipes --dir "$OUT/downloaded"
shasum -a 256 "$OUT/release/"* "$OUT/downloaded/"*
gh release view "$TAG" --repo romancone/utm-recipes --json assets --jq '.assets[] | "\(.digest)  \(.name)"'
python3 catalog/catalog.py site "$OUT/page" --assets "$OUT/downloaded"
```

Every file must have one SHA-256 in all three places, and the ZIP's must be the `sha256` in the manifest. Then publish, and repeat the download and the comparison with the public release:

```bash
gh release edit "$TAG" --repo romancone/utm-recipes --draft=false
```

The catalog offers the release after the next run of the `publish` workflow: start it by hand, or wait for the daily run. It compares the public release with the recipe again. If they differ it offers neither Download nor Open in UTM for that base, says why in its log, and still offers Build yourself. No other archive stands in. GitHub Pages must use GitHub Actions as its source; the maintainer sets that once.

To check a downloaded archive in UTM without any private file, give the verifier the two public files:

```bash
utm-cli verify linux --archive "$OUT/downloaded/$TAG-utm.zip" --manifest "$OUT/downloaded/$TAG.manifest.json"
```

## Sources and notices

A released image passes other people's software on, so every release has one page in [docs/sources](sources/), named like the tag, and its release notes link to that page at the tagged commit. The page lists every package of the image with its exact version, as the build report recorded it, with a link to its source on [Debian Snapshot](https://snapshot.debian.org/), the licenses, and the statement that the image is not an official Debian image. Write it from the build report of the very build that is released, and merge it before the tag is made. The release holds the two files and nothing else: no source archive and no third file.

## 5. Check the public release

Signed out of GitHub, on the Mac that built the image, test Download, Open in UTM and Build yourself from the [README](../README.md). Use only published files, one VM at a time. On Debian test all three ways. On Ubuntu test Build yourself, and confirm that the catalog shows neither Download nor Open in UTM for it.

## Withdraw a release

With the maintainer's approval, turn the release back into a draft and run the `publish` workflow: the catalog stops offering it. Keep the tag and the assets, and say in the release notes that it is withdrawn and why. Once the freeze is in force, publish the fix as a new revision.

A release whose recipe has moved on is not withdrawn by hand: the catalog stops offering it by itself, because its manifest no longer matches the pins. The published archive and manifest stay as they are.
