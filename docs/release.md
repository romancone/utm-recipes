# Release a base image

A release publishes one VM archive for one base revision. The archive is built and tested on an Apple Silicon Mac by a person logged in to it. GitHub Actions repeats the portable checks and deploys the download page; the release itself does not depend on it.

Do not register the build Mac as a self-hosted runner: this repository is public, and a pull request could then run code on it. Build only reviewed commits.

**Each of these needs the maintainer's explicit approval: push, merge, tag, upload, publish.** Never move a release tag, and never replace an asset. Changed bytes get a new revision.

```bash
TAG=ubuntu-26.04-arm64-r1
OUT=~/utm-data/images/$TAG-release
```

## 1. Build from clean checkouts

Clone this repository and the pinned builder into new folders and build as in [Build the image](build.md), with `--output "$OUT"`. Build from the commit with the reviewed recipe. The manifest records that commit; it must stay in the history, so merge with a merge commit, not a squash or rebase.

Run the builder's offline tests first: `utm-cli/Tests/builder/run`.

## 2. Verify

Identity of two clones of an unbooted template, with the pinned verifier unchanged:

```bash
utm-cli/builder/ubuntu/verify --clone \
  --archive "$OUT/$TAG-utm.zip" --manifest "$OUT/$TAG.manifest.json" --sealed "$OUT/$TAG.utm"
```

This does not run Compose or inference. For those, follow [the walkthrough](walkthrough.md) on one more fresh clone, with the recipe from this checkout. Its last check must show `Virtio-GPU Venus` and every layer offloaded, and the answer must be useful.

## 3. Record

1. Write the evidence, with the archive's digests and the exact versions, to `docs/results/<tag>.md` and commit.
2. Put the two files to publish in one new folder: the archive, and the public manifest that the builder derives from its own. The builder's full manifest, `SHA256SUMS` and logs stay on the Mac.

```bash
mkdir "$OUT/release"
cp "$OUT/$TAG-utm.zip" "$OUT/release/"
utm-cli/builder/shared/public-manifest "$OUT/$TAG.manifest.json" > "$OUT/release/$TAG.manifest.json"
```

3. Check them against the commit that will be tagged, in a clean checkout:

```bash
python3 catalog/test_catalog.py
python3 catalog/catalog.py site "$OUT/page" --assets "$OUT/release"
```

The last command must end with `1 download` and no error. It hashes the archive and compares it and the manifest with the pins of this checkout. `$OUT/page/index.html` is the download page as it will be published.

The public manifest holds only `os`, `release`, `arch`, `revision`, `built_utc`, `sha256` (of the ZIP), `recipe.commit`, `recipe.source_sha256`, `recipe.cloud_init_sha256` and `builder.commit`. The four first fields, joined with `-`, are the tag.

## 4. Tag and publish

After approval and merge, in a clean checkout of the merge commit. `gh auth status` must show the account that owns the release.

```bash
git tag "$TAG" && git push origin "refs/tags/$TAG"
git ls-remote origin "refs/tags/$TAG"
gh release create "$TAG" --repo romancone/utm-recipes --verify-tag --draft --title "$TAG" \
  --notes "Ubuntu 26.04 ARM64 r1 for stock UTM. Start with the README." \
  "$OUT/release/$TAG-utm.zip" "$OUT/release/$TAG.manifest.json"
```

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

The download page offers the release after the next run of the `publish` workflow: start it by hand, or wait for the daily run. It compares the public release with the recipe again and fails, offering nothing, if they differ. GitHub Pages must use GitHub Actions as its source; the maintainer sets that once.

To check a downloaded archive in UTM without any private file, give the verifier the two public files:

```bash
utm-cli/builder/ubuntu/verify --clone --archive "$OUT/downloaded/$TAG-utm.zip" --manifest "$OUT/downloaded/$TAG.manifest.json"
```

## 5. Check the public release

Signed out of GitHub, on the Mac that built the image, test Download, Open in UTM and Build yourself from the [README](../README.md). Use only published files, one VM at a time.

## Withdraw a release

Turn the release back into a draft and run the `publish` workflow: the page stops offering it. Keep the tag and the assets, and say in the release notes that it is withdrawn and why. Publish the fix as a new revision.
