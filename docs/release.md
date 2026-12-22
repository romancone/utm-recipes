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
2. Put the three assets in one new folder and check them against the commit that will be tagged, in a clean checkout:

```bash
mkdir "$OUT/assets"
cp "$OUT/$TAG-utm.zip" "$OUT/$TAG.manifest.json" "$OUT/SHA256SUMS" "$OUT/assets/"
python3 catalog/test_catalog.py
python3 catalog/catalog.py site "$OUT/page" --assets "$OUT/assets"
```

The last command must end with `1 download` and no error. It hashes the files and compares them, `SHA256SUMS` and the manifest with the pins of this checkout. `$OUT/page/index.html` is the download page as it will be published.

## 4. Tag and publish

After approval and merge, in a clean checkout of the merge commit. `gh auth status` must show the account that owns the release.

```bash
git tag "$TAG" && git push origin "refs/tags/$TAG"
gh release create "$TAG" --repo romancone/utm-recipes --verify-tag --draft --title "$TAG" \
  --notes "Ubuntu 26.04 ARM64 r1 for stock UTM. Start with the README." "$OUT/assets/"*
```

A draft is not public. Download it again, compare the downloaded bytes the same way, and then publish:

```bash
gh release download "$TAG" --repo romancone/utm-recipes --dir "$OUT/downloaded"
python3 catalog/catalog.py site "$OUT/page" --assets "$OUT/downloaded"
gh release edit "$TAG" --repo romancone/utm-recipes --draft=false
```

The download page offers the release after the next run of the `publish` workflow: start it by hand, or wait for the daily run. It compares the public release with the recipe again and fails, offering nothing, if they differ. GitHub Pages must use GitHub Actions as its source; the maintainer sets that once.

## 5. Check the public release

Signed out of GitHub, on the Mac that built the image, test Download, Open in UTM and Build yourself from the [README](../README.md). Use only published files, one VM at a time.

## Withdraw a release

Turn the release back into a draft and run the `publish` workflow: the page stops offering it. Keep the tag and the assets, and say in the release notes that it is withdrawn and why. Publish the fix as a new revision.
